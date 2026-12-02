# The browser firmware patcher (`site/`)

A static, in-browser patcher for Yaesu FT-710 `.SFL` update files, served by GitHub
Pages. It is this project's own replacement for the FTX-1 page at
`ftx-1-mod.sq9pd.pl`, rebuilt from scratch for the FT-710. It is the work of
[project #13](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/13).

The page is self-contained: no build step, no dependencies, and **no network at
runtime**. Everything runs locally in the browser on a file the user already owns.

## What the page does

1. The user picks **their own** stock `.SFL` file with the browser File API. The file
   is read locally; it is never uploaded.
2. The page computes the file's SHA-256 and identifies which image and version it is.
3. The user chooses a listed modification whose target matches their file.
4. The page decodes the `.SFL`, applies the modification's byte edits to the decoded
   image, re-encodes a byte-exact `.SFL` with a corrected checksum, and verifies four
   SHA-256 hashes at every stage.
5. If and only if all four hashes match, the page offers the modified `.SFL` for
   download (an in-memory `blob:` URL). No hash match means no download.

The stock firmware is copyrighted by Yaesu. It is never hosted or redistributed here
or on the page. The page only changes a file the user already has, on their own
machine, and **never uploads anything** — the strict Content-Security-Policy below
makes a network request impossible.

### Files

- [`../site/index.html`](../site/index.html) — the page and its strict CSP.
- [`../site/app.js`](../site/app.js) — UI glue (File API in, `blob:` download out).
- [`../site/sfl.js`](../site/sfl.js) — the SFL engine (parse, cipher, salted CRC-32,
  decode/encode). A faithful JavaScript port of this project's own Python tools
  `upstream/tools/sfl_decode.py`, `upstream/tools/sfl_encode.py` and
  `upstream/tools/sfl_header.py`. It is **not** derived from `sq9pd/Yaesu-FTX-1-mod`,
  which carries no licence; see [credits](credits.md).
- [`../site/styles.css`](../site/styles.css) — styling (light and dark).
- [`../site/mods/`](../site/mods/) — the mods, one JSON file each (data only).
- [`../tools/site/make_mod.py`](../tools/site/make_mod.py) — fills a mod's four pins
  from a real stock file.
- [`../tools/site/embed_mods.py`](../tools/site/embed_mods.py) — embeds the mod JSON
  into `index.html` (see "Why mods are embedded").
- [`../tools/site/xval.mjs`](../tools/site/xval.mjs) — cross-checks the JS engine
  against a mod's pins using a real stock file.

### Scope of the engine

The browser engine handles only the raw-payload images: DISPLAY (tag `PC`) and IFDSP
(tag `ID`), for which the decoded image is exactly the decoded payload. MAIN (`MC`,
Motorola S-records) and SDR (`SR`, ASCII hex) are out of scope for the page.

## Four-hash safety model

Each mod carries four SHA-256 **pins**, written by `make_mod.py` from the real stock
file using the Python reference tools:

| Pin | Covers |
|---|---|
| `input_sfl` | the stock `.SFL` the user supplies |
| `input_image` | the decoded image of that stock `.SFL` |
| `output_image` | the decoded image after the edits are applied |
| `output_sfl` | the re-encoded `.SFL` (with the corrected salted CRC-32) |

The page recomputes all four with WebCrypto `crypto.subtle.digest` as it works, and
**refuses to produce or offer a download if any pin mismatches**, showing which stage
failed. This guards against the wrong file, a corrupted read, an edit whose expected
old bytes do not match, or any drift between the page and the reference tools. The
edits themselves are checked too: each edit must be **same-length** (the image size
never changes), **non-overlapping**, and its recorded old bytes must be present before
it is applied.

The example mod is cosmetic only: it rewrites an on-screen banner label on DISPLAY
V01-08 and touches no code, no update logic, and nothing in the DISPLAY protected
regions (`upstream/docs/baselines/DISPLAY_V0108_protected.json`). No transmit, band,
power, or frequency behaviour is ever changed — those are out of scope and must not
appear in any mod. See [safety](safety.md).

## How to add a mod

1. Write a JSON file in `site/mods/`. Give it a human `name` and `description`, a
   `target` (`tag`, `image`, `version`, `input_sfl_name`), and an `edits` list. Each
   edit is `{ "offset": <int, in the DECODED image>, "old": "<hex>", "new": "<hex>",
   "note": "..." }`. Keep edits same-length and non-overlapping, and cosmetic
   (no TX/band/power/frequency changes). Leave `pins` empty.
2. Fill the pins from a real stock file you own (never committed):
   `python3 -I tools/site/make_mod.py --stock /path/to/STOCK.SFL --mod site/mods/NAME.json --write`
3. Re-embed the mods into the page:
   `python3 -I tools/site/embed_mods.py`
4. Cross-check the JS engine reproduces the pins:
   `node tools/site/xval.mjs /path/to/STOCK.SFL site/mods/NAME.json`

Mods are data only and licence-safe: they contain hashes and a few bytes of the
decoded image (for the example, an ASCII display label), never firmware code and never
a whole image.

### Why mods are embedded, and the strict CSP

`index.html` sets, via a `<meta http-equiv>` tag, the policy:

```
default-src 'self'; connect-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'
```

`connect-src 'none'` is the point: the app must work with **zero** network requests,
so it cannot `fetch()` or `import` the mod JSON at runtime (browsers route a JSON
module fetch through `connect-src`, which blocks it). Instead the canonical
`site/mods/*.json` files are embedded verbatim into `index.html` as inline
`<script type="application/json" class="mod-data">` blocks, which `app.js` reads from
the DOM. `tools/site/embed_mods.py` keeps `index.html` in sync with the JSON files;
`python3 -I tools/site/embed_mods.py --check` fails if they have drifted.

## How Pages deploys

[`../.github/workflows/pages.yml`](../.github/workflows/pages.yml) publishes `site/`
with GitHub Actions Pages (`actions/upload-pages-artifact` from `site/`, then
`actions/deploy-pages`), using the standard `pages` and `id-token` permissions and the
`github-pages` environment, on every push to `main` that touches `site/` and on manual
dispatch.

**The owner must enable it once:** repository Settings -> Pages -> Build and deployment
-> Source -> **GitHub Actions**. The workflow cannot enable Pages itself. Until then the
deploy job will not publish.

## Cross-validation

The JS engine was proven to match the Python reference byte-for-byte, using the real
stock DISPLAY file without committing it:

- Decoding `FT-710_DISPLAY_V0108.SFL` with `upstream/tools/sfl_decode.py` and with
  `site/sfl.js` under Node gives the same decoded-image SHA-256.
- An unmodified re-encode in JS reproduces the original `.SFL` byte-for-byte.
- `make_mod.py` and `upstream/tools/sfl_encode.py` (the full tool) both produce the
  example mod's `output_sfl`, and `site/sfl.js` produces the same bytes.
- `tools/site/xval.mjs` confirms the JS engine reproduces all four pins from the real
  stock file, i.e. the page would allow the download.

Never commit any `.SFL`, decoded image, or firmware bytes (see [safety](safety.md) and
`.gitignore`).
