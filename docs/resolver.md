# Symbol → offset resolver

`tools/resolve_symbol.py` turns a **DISPLAY symbol name** or a **literal ASCII string**
into a **file offset** into a decoded DISPLAY image. It exists so a patch spec can say
*"patch the `fb_clear_all` function"* or *"patch the label `FT-710`"* instead of carrying a
raw, brittle file offset that has to be recomputed by hand.

This is step 2 of the custom-firmware platform
([projects/custom-firmware-platform.md](projects/custom-firmware-platform.md), issue #12).

It is **standalone**: it does not import or depend on the patch-spec / pipeline code
(issue #11). A separate pull request wires it into the applier. It is **read-only** and
**never touches a radio** — it reads committed text tables and, for `--string`, reads one
decoded image file; it writes nothing and connects to nothing.

## What it does

### Names → offset

The DISPLAY image loads at **`0x20100000`** (on-chip RAM), and file offset 0 is that
address **[fact, upstream@12a9988]**
([upstream/docs/memory-maps.md](../upstream/docs/memory-maps.md), "DISPLAY (PC image …)":
*"Load base: 0x20100000 … File offset 0 = 0x20100000"*). So for a symbol at runtime
address `A`:

```
file_offset = A - 0x20100000
```

The tool looks the name up in the committed DISPLAY symbol tables, takes the runtime
address (and the size, for functions), applies that subtraction, and prints the result.
A name whose address is below the load base is rejected — it is not inside the DISPLAY
image.

### `--string "text"` → offset(s)

The tool finds **every** byte offset of the ASCII `text` in the decoded image, and reports
the string's length and each offset. Useful for licence-safe UI / label / version strings
that a mod rewrites in place.

## Tables it reads

All are read-only, inside the pinned `upstream/` submodule, and searched in this order:

| Table | Contents | Columns used |
|---|---|---|
| `upstream/decomp/display/functions.tsv` | DISPLAY functions (always present) | `entry` (hex), `name`, `size` (decimal) |
| `upstream/src/display/aliases.tsv` | symbol aliases, if present at the pin | address, name, (size) |
| `upstream/src/display/data_symbols.tsv` | data symbols, if present at the pin | address, name, (size) |

Only `functions.tsv` is guaranteed at the current pin (`12a9988`); the other two are
read when they exist and skipped silently when they do not. The reader skips `#` comment
lines and blank lines, and finds the address / name / size columns from a header row when
one is present.

## Usage

Resolve a function name (the `.bin` argument is required for a uniform CLI but is not read
for a name lookup):

```
$ python3 -I tools/resolve_symbol.py DECODED.bin fb_clear_all
{
  "query": "fb_clear_all",
  "kind": "symbol",
  "runtime_address": "0x20132f84",
  "offset": 208772,
  "offset_hex": "0x32f84",
  "size": 40,
  "source": "upstream/decomp/display/functions.tsv"
}
```

Resolve a literal string in a decoded image:

```
$ python3 -I tools/resolve_symbol.py DECODED.bin --string "FT-710"
{
  "query": "FT-710",
  "kind": "string",
  "length": 6,
  "count": 23,
  "offsets": [ { "dec": 21759, "hex": "0x54ff" }, ... ]
}
```

A missing name or an absent string prints a message to stderr and exits non-zero:

```
$ python3 -I tools/resolve_symbol.py DECODED.bin no_such_symbol ; echo $?
resolve_symbol: symbol 'no_such_symbol' not found in: upstream/decomp/display/functions.tsv
2
```

### Getting a decoded image for `--string`

The `.bin` is a decoded DISPLAY image. Decode your **own** stock `.SFL` with the upstream
tool, writing the output outside the repository (decoded firmware is never committed —
[AGENTS.md](../AGENTS.md) hard rule 3):

```
python3 -I upstream/tools/sfl_decode.py --raw <your>_DISPLAY_V0108.SFL /tmp/display.bin
```

## Tests

`tools/tests/test_resolve_symbol.py` (stdlib only, no radio, no firmware required):

```
python3 -I tools/tests/test_resolve_symbol.py
```

It resolves three known DISPLAY functions and asserts the file offset equals
`entry − 0x20100000` with the entry and size read live from `functions.tsv`; finds a known
string in a synthetic image (and, when `RESOLVE_DISPLAY_BIN` points to a real decoded
image, the `FT-710` label in it); and asserts a bogus name and an absent string both exit
non-zero.

## Scope

In: name → offset, string → offset(s), for the DISPLAY image. Out: writing patches,
decoding/encoding `.SFL` files, and any other image — all handled elsewhere in the
platform. This tool only resolves.
