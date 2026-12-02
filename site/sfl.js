// sfl.js - Yaesu FT-710 .SFL engine, ported from this repository's own Python
// tools: upstream/tools/sfl_header.py, sfl_decode.py, sfl_encode.py.
//
// Everything here runs in the browser on the user's own file. Nothing is uploaded.
// This is a faithful JS port of the owner's Python; it is NOT derived from
// sq9pd / Yaesu-FTX-1-mod (which has no licence).
//
// Scope: raw-payload images only (tag PC = DISPLAY, ID = IFDSP). For those the
// decoded image is exactly the decoded payload. MAIN (MC, S-records) and SDR
// (SR, ASCII hex) are out of scope and rejected.

// --- constants (taken verbatim from upstream/tools/sfl_decode.py) ------------

// 43-byte subtractive-cipher key: a permutation of 1..43 from the DISPLAY .data
// section (decoder at VMA 0x2011497C in DISPLAY V01-08).
const KEY_HEX =
  "1e271b1211161917242529" +
  "1c0d0b06040301020507" +
  "0c0e0f181d20222a2b08" +
  "090a101314151a1f2128" +
  "2326";
// Salt appended to the CRC-32 (DISPLAY routine at 0x20114A64).
const CRC_SALT_HEX = "a6ec9e13";

const COMMENT_LEN = 512;        // 8 lines x 64 bytes
const TAGLINE_LEN = 64;
const PAYLOAD_OFF = COMMENT_LEN + TAGLINE_LEN; // 0x240
const LINE_LEN = 64;
const BOX_LINE = 62;            // comment-box text columns before CRLF

const RAW_TAGS = new Set(["PC", "ID"]);
const IMG_NAMES = { MC: "MAIN", PC: "DISPLAY", ID: "IFDSP", SR: "SDR" };

function hexToBytes(hex) {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.substr(i * 2, 2), 16);
  return out;
}

export const KEY = hexToBytes(KEY_HEX);
export const CRC_SALT = hexToBytes(CRC_SALT_HEX);

// Sanity: KEY must be a permutation of 1..43 (mirrors the assert in sfl_decode.py).
(function checkKey() {
  if (KEY.length !== 43) throw new Error("SFL KEY must be 43 bytes");
  const sorted = Array.from(KEY).sort((a, b) => a - b);
  for (let i = 0; i < 43; i++) {
    if (sorted[i] !== i + 1) throw new Error("SFL KEY is not a permutation of 1..43");
  }
})();

// --- CRC-32 / ISO-HDLC (zlib-compatible, supports continuation) --------------

const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
    t[n] = c >>> 0;
  }
  return t;
})();

// Equivalent to Python zlib.crc32(bytes, crc): init==final-xor of 0xFFFFFFFF,
// so crc32(a) then crc32(b, that) continues the running CRC exactly as zlib does.
export function crc32(bytes, crc = 0) {
  let c = (crc ^ 0xFFFFFFFF) >>> 0;
  for (let i = 0; i < bytes.length; i++) {
    c = (CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8)) >>> 0;
  }
  return (c ^ 0xFFFFFFFF) >>> 0;
}

// sfl_crc(payload) = zlib.crc32(CRC_SALT, zlib.crc32(payload)) & 0xFFFFFFFF
export function sflCrc(payload) {
  return crc32(CRC_SALT, crc32(payload)) >>> 0;
}

// --- cipher ------------------------------------------------------------------

export function decode(payload) {
  const n = KEY.length;
  const out = new Uint8Array(payload.length);
  for (let i = 0; i < payload.length; i++) out[i] = (payload[i] - KEY[i % n]) & 0xFF;
  return out;
}

export function encode(plain) {
  const n = KEY.length;
  const out = new Uint8Array(plain.length);
  for (let i = 0; i < plain.length; i++) out[i] = (plain[i] + KEY[i % n]) & 0xFF;
  return out;
}

// --- header ------------------------------------------------------------------

const ascii = (bytes) => {
  let s = "";
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return s;
};

// Port of sfl_header.parse(): validates the comment box and the tag line.
export function parseHeader(data) {
  if (data.length < PAYLOAD_OFF) throw new Error("file shorter than SFL header");
  for (let i = 0; i < 8; i++) {
    const line = data.subarray(i * LINE_LEN, (i + 1) * LINE_LEN);
    const ok = line[0] === 0x2A /* '*' */ &&
      line[LINE_LEN - 3] === 0x2A && line[LINE_LEN - 2] === 0x0D && line[LINE_LEN - 1] === 0x0A;
    if (!ok) throw new Error(`comment line ${i} malformed`);
  }
  const fields = {};
  for (let i = 0; i < 8; i++) {
    const text = ascii(data.subarray(i * LINE_LEN, (i + 1) * LINE_LEN));
    const m = text.match(/^\*\s+\[([A-Z ]+)\]\s*:\s*(.*?)\s*\*\r\n$/);
    if (m) fields[m[1]] = m[2];
  }
  const title = ascii(data.subarray(LINE_LEN + 1, 2 * LINE_LEN - 3)).trim();
  const tagline = data.subarray(COMMENT_LEN, PAYLOAD_OFF);
  if (!(tagline[TAGLINE_LEN - 2] === 0x0D && tagline[TAGLINE_LEN - 1] === 0x0A)) {
    throw new Error("tag line not CRLF-terminated");
  }
  const tokens = ascii(tagline).trim().split(/\s+/);
  if (tokens.length < 3) throw new Error("tag line needs 3 tokens");
  return {
    title,
    fields,
    tag: tokens[0],
    length: parseInt(tokens[1], 10),
    checksum: (parseInt(tokens[2], 16) >>> 0),
    payloadOffset: PAYLOAD_OFF,
    payloadLength: data.length - PAYLOAD_OFF,
  };
}

// Port of sfl_encode.make_tagline(): "<tag:16><length:16><crc:08X>" padded to 62 + CRLF.
export function makeTagline(tag, length, crc) {
  const s = tag.padEnd(16) + String(length).padEnd(16) +
    crc.toString(16).toUpperCase().padStart(8, "0");
  const line = s.padEnd(BOX_LINE) + "\r\n";
  const out = new Uint8Array(TAGLINE_LEN);
  for (let i = 0; i < line.length; i++) out[i] = line.charCodeAt(i) & 0xFF;
  return out;
}

// --- high-level container operations ----------------------------------------

export function imageName(tag) {
  return IMG_NAMES[tag] || "?";
}

// Decode a .SFL into { header, payload, image }. For PC/ID the decoded image is
// the decoded payload. CRC is verified against the header.
export function decodeSfl(data) {
  const header = parseHeader(data);
  if (!RAW_TAGS.has(header.tag)) {
    throw new Error(`tag ${header.tag} (${imageName(header.tag)}) is not a raw-payload image; ` +
      "this tool supports DISPLAY (PC) and IFDSP (ID) only");
  }
  const payload = data.subarray(header.payloadOffset);
  const crc = sflCrc(payload);
  if (crc !== header.checksum) {
    throw new Error(`SFL CRC mismatch: computed ${crc.toString(16)}, header ${header.checksum.toString(16)}`);
  }
  const image = decode(payload);
  return { header, payload, image };
}

// Re-encode a (patched) decoded image into a complete .SFL container:
// original comment box (bytes 0..512) + fresh tag line + encoded payload.
// Byte-for-byte identical to tools/site/make_mod.py's rebuild_sfl() and to the
// stock file when `image` is the unmodified decoded payload.
export function encodeSfl(originalData, header, image) {
  const enc = encode(image);
  const crc = sflCrc(enc);
  const total = PAYLOAD_OFF + enc.length;
  const tagline = makeTagline(header.tag, total, crc);
  const out = new Uint8Array(COMMENT_LEN + TAGLINE_LEN + enc.length);
  out.set(originalData.subarray(0, COMMENT_LEN), 0);
  out.set(tagline, COMMENT_LEN);
  out.set(enc, PAYLOAD_OFF);
  return out;
}

// Apply same-length, non-overlapping edits to a decoded image.
// Each edit: { offset, old: hexString, new: hexString }. Verifies old bytes.
export function applyEdits(image, edits) {
  const out = new Uint8Array(image); // copy
  const seen = [];
  edits.forEach((e, i) => {
    const off = e.offset;
    const oldB = hexToBytes(e.old);
    const newB = hexToBytes(e.new);
    if (oldB.length !== newB.length) {
      throw new Error(`edit ${i}: old/new lengths differ; edits must be same-length`);
    }
    if (off < 0 || off + oldB.length > out.length) {
      throw new Error(`edit ${i}: offset 0x${off.toString(16)}+${oldB.length} outside image`);
    }
    for (const [s0, s1] of seen) {
      if (off < s1 && off + oldB.length > s0) throw new Error(`edit ${i}: overlaps an earlier edit`);
    }
    seen.push([off, off + oldB.length]);
    for (let j = 0; j < oldB.length; j++) {
      if (out[off + j] !== oldB[j]) {
        throw new Error(`edit ${i}: expected old byte 0x${oldB[j].toString(16)} at ` +
          `0x${(off + j).toString(16)}, found 0x${out[off + j].toString(16)}`);
      }
    }
    out.set(newB, off);
  });
  return out;
}

// --- hashing -----------------------------------------------------------------

export async function sha256Hex(bytes) {
  // Copy into a standalone ArrayBuffer so subarray views hash correctly.
  const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const digest = await crypto.subtle.digest("SHA-256", buf);
  const b = new Uint8Array(digest);
  let s = "";
  for (let i = 0; i < b.length; i++) s += b[i].toString(16).padStart(2, "0");
  return s;
}
