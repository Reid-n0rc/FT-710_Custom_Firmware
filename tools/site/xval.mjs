// xval.mjs - cross-validate the browser SFL engine (site/sfl.js) against a mod's
// committed SHA-256 pins, using a real stock .SFL the operator supplies.
//
// Usage:
//   node tools/site/xval.mjs <stock.SFL> <site/mods/NAME.json>
//
// It never writes firmware to disk and never touches the network. It proves that
// the JS engine, fed the real stock file, reproduces the four pins that
// tools/site/make_mod.py wrote from this project's own Python tools - i.e. the
// browser would (and only would) allow the download. Exit 0 if every check passes.
//
// To also confirm the Python reference agrees byte-for-byte, decode the same stock
// file with `python3 -I upstream/tools/sfl_decode.py --raw STOCK out.bin` and compare
// its SHA-256 to the input_image printed here (see docs/site.md, "Cross-validation").

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const sfl = await import(resolve(here, "..", "..", "site", "sfl.js"));

const [stockPath, modPath] = process.argv.slice(2);
if (!stockPath || !modPath) {
  console.error("usage: node tools/site/xval.mjs <stock.SFL> <site/mods/NAME.json>");
  process.exit(2);
}

const data = new Uint8Array(readFileSync(stockPath));
const mod = JSON.parse(readFileSync(modPath, "utf8"));
let fail = 0;
const check = (name, cond) => { console.log(`${cond ? "PASS" : "FAIL"}  ${name}`); if (!cond) fail++; };

const { header, image } = sfl.decodeSfl(data);
const inSfl = await sfl.sha256Hex(data);
const inImg = await sfl.sha256Hex(image);
check("input_sfl pin", inSfl === mod.pins.input_sfl);
check("input_image pin", inImg === mod.pins.input_image);

// Unmodified re-encode must reproduce the original byte-for-byte.
const reenc = sfl.encodeSfl(data, header, image);
check("unmodified re-encode byte-exact vs original",
  reenc.length === data.length && reenc.every((b, i) => b === data[i]));

const patched = sfl.applyEdits(image, mod.edits);
const outImg = await sfl.sha256Hex(patched);
check("output_image pin", outImg === mod.pins.output_image);

const outSfl = sfl.encodeSfl(data, header, patched);
const outSflHash = await sfl.sha256Hex(outSfl);
check("output_sfl pin", outSflHash === mod.pins.output_sfl);

// Output must re-decode to the patched image with a valid header CRC.
const rt = sfl.decodeSfl(outSfl);
check("output .SFL re-decodes to patched image", (await sfl.sha256Hex(rt.image)) === mod.pins.output_image);

console.log(`\ninput_image  = ${inImg}`);
console.log(fail ? `\n${fail} CHECK(S) FAILED` : "\nALL CHECKS PASS - the browser would allow this download");
process.exit(fail ? 1 : 0);
