// Add an uncompressed PNG international-text chunk before the canvas PNG's IEND.
const crcTable = Uint32Array.from({length: 256}, (_, index) => {
  for (let bit = 0; bit < 8; bit++) index = (index >>> 1) ^ ((index & 1) ? 0xedb88320 : 0);
  return index;
});

export function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) crc = (crc >>> 8) ^ crcTable[(crc ^ byte) & 0xff];
  return (crc ^ 0xffffffff) >>> 0;
}

export function embedBackup(png, backup) {
  if (!backup) throw new Error("Battleboard backup data is unavailable. Refresh and try again.");
  const encoder = new TextEncoder();
  const header = encoder.encode("iTXtFantasia Battleboard\0\0\0\0\0");
  const json = encoder.encode(JSON.stringify(backup));
  const chunk = new Uint8Array(8 + header.length + json.length);
  const data = new DataView(chunk.buffer);
  data.setUint32(0, header.length - 4 + json.length);
  chunk.set(header, 4);
  chunk.set(json, 4 + header.length);
  data.setUint32(chunk.length - 4, crc32(chunk.subarray(4, -4)));
  return new Blob([png.slice(0, -12), chunk, png.slice(-12)], {type: "image/png"});
}
