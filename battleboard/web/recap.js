// Package already-compressed PNGs as a ZIP using the ZIP "stored" method.
const crcTable = Uint32Array.from({length: 256}, (_, index) => {
  for (let bit = 0; bit < 8; bit++) index = (index >>> 1) ^ ((index & 1) ? 0xedb88320 : 0);
  return index;
});

function header(length, signature) {
  const bytes = new Uint8Array(length);
  const data = new DataView(bytes.buffer);
  data.setUint32(0, signature, true);
  return {bytes, word: (offset, value) => data.setUint16(offset, value, true),
    integer: (offset, value) => data.setUint32(offset, value, true)};
}

export async function buildRecapZip(names, render) {
  if (!names.length) throw new Error("No recorded turns are available.");
  if (names.length > 65535) throw new Error("Export a smaller range of rounds.");
  const files = [], directory = [];
  let offset = 0, directorySize = 0;
  const encoder = new TextEncoder();
  for (const [index, name] of names.entries()) {
    const filename = encoder.encode(name + ".png");
    const png = await render(index);
    const bytes = new Uint8Array(await png.arrayBuffer());
    let crc = 0xffffffff;
    for (const byte of bytes) crc = (crc >>> 8) ^ crcTable[(crc ^ byte) & 0xff];
    crc ^= 0xffffffff;
    const local = header(30, 0x04034b50);
    local.word(4, 20);
    local.word(12, 33); // DOS date 1980-01-01
    local.integer(14, crc);
    local.integer(18, png.size);
    local.integer(22, png.size);
    local.word(26, filename.length);
    const entry = header(46, 0x02014b50);
    entry.word(4, 20);
    entry.word(6, 20);
    entry.word(14, 33);
    entry.integer(16, crc);
    entry.integer(20, png.size);
    entry.integer(24, png.size);
    entry.word(28, filename.length);
    entry.integer(42, offset);
    files.push(local.bytes, filename, png);
    directory.push(entry.bytes, filename);
    offset += local.bytes.length + filename.length + png.size;
    directorySize += entry.bytes.length + filename.length;
    if (offset + directorySize + 22 > 0xffffffff) throw new Error("Export a smaller range of rounds.");
  }
  const end = header(22, 0x06054b50);
  end.word(8, names.length);
  end.word(10, names.length);
  end.integer(12, directorySize);
  end.integer(16, offset);
  return new Blob([...files, ...directory, end.bytes], {type: "application/zip"});
}
