import type { StandardPackMeta, StandardRenderedCard } from '@/types/standard-export';

export interface ZipEntry {
  path: string;
  data: Uint8Array | string;
}

const TEXT_ENCODER = new TextEncoder();

// Precomputed IEEE 802.3 CRC-32 lookup table
const CRC32_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let j = 0; j < 8; j++) {
      c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    }
    table[i] = c >>> 0;
  }
  return table;
})();

export function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    crc = CRC32_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

export function safeArchiveSegment(raw: string, fallback = 'export'): string {
  const cleaned = String(raw || '')
    .trim()
    .replace(/^:+/, '')
    .replace(/[:/\\?*|"<> \t\r\n]+/g, '_')
    .replace(/^[._]+|[._]+$/g, '');
  return cleaned || fallback;
}

export function dataUrlToBytes(dataUrl: string): { bytes: Uint8Array; mime: string } {
  const commaIdx = dataUrl.indexOf(',');
  if (!dataUrl.startsWith('data:') || commaIdx < 0) {
    throw new Error('Invalid image DataURL');
  }
  const header = dataUrl.slice(5, commaIdx);
  const mime = header.split(';', 1)[0]?.trim() || 'application/octet-stream';
  const b64 = dataUrl.slice(commaIdx + 1);
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return { bytes, mime };
}

function dosTimestamp(date: Date = new Date()): { dosTime: number; dosDate: number } {
  const year = Math.max(1980, date.getFullYear());
  const month = date.getMonth() + 1;
  const day = date.getDate();
  const hours = date.getHours();
  const minutes = date.getMinutes();
  const seconds = Math.floor(date.getSeconds() / 2);
  const dosTime = (hours << 11) | (minutes << 5) | seconds;
  const dosDate = ((year - 1980) << 9) | (month << 5) | day;
  return { dosTime, dosDate };
}

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
}

/**
 * Zero-dependency PKZIP archive builder using STORE (method 0) and UTF-8 names.
 */
export function buildZipBytes(entries: ZipEntry[]): Uint8Array {
  const { dosTime, dosDate } = dosTimestamp();
  const localParts: Uint8Array[] = [];
  const centralParts: Uint8Array[] = [];
  let offset = 0;

  for (const entry of entries) {
    const normalizedPath = entry.path.replace(/\\/g, '/').replace(/^\/+/, '');
    const nameBytes = TEXT_ENCODER.encode(normalizedPath);
    const dataBytes = typeof entry.data === 'string'
      ? TEXT_ENCODER.encode(entry.data)
      : entry.data;
    const checksum = crc32(dataBytes);
    const size = dataBytes.byteLength;

    // Local file header (30 bytes + filename)
    const localHeader = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(localHeader.buffer);
    lv.setUint32(0, 0x04034b50, true); // Local file header signature
    lv.setUint16(4, 20, true); // Version needed (2.0)
    lv.setUint16(6, 0x0800, true); // UTF-8 flag
    lv.setUint16(8, 0, true); // Compression method: STORE
    lv.setUint16(10, dosTime, true);
    lv.setUint16(12, dosDate, true);
    lv.setUint32(14, checksum, true);
    lv.setUint32(18, size, true);
    lv.setUint32(22, size, true);
    lv.setUint16(26, nameBytes.length, true);
    lv.setUint16(28, 0, true); // Extra field length
    localHeader.set(nameBytes, 30);

    localParts.push(localHeader, dataBytes);

    // Central directory header (46 bytes + filename)
    const centralHeader = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(centralHeader.buffer);
    cv.setUint32(0, 0x02014b50, true); // Central directory signature
    cv.setUint16(4, 20, true); // Version made by
    cv.setUint16(6, 20, true); // Version needed
    cv.setUint16(8, 0x0800, true); // UTF-8 flag
    cv.setUint16(10, 0, true); // Method: STORE
    cv.setUint16(12, dosTime, true);
    cv.setUint16(14, dosDate, true);
    cv.setUint32(16, checksum, true);
    cv.setUint32(20, size, true);
    cv.setUint32(24, size, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint16(30, 0, true); // Extra length
    cv.setUint16(32, 0, true); // Comment length
    cv.setUint16(34, 0, true); // Disk number start
    cv.setUint16(36, 0, true); // Internal attrs
    cv.setUint32(38, 0, true); // External attrs
    cv.setUint32(42, offset, true); // Relative offset of local header
    centralHeader.set(nameBytes, 46);

    centralParts.push(centralHeader);
    offset += localHeader.byteLength + size;
  }

  const centralDirSize = centralParts.reduce((sum, p) => sum + p.byteLength, 0);
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true); // End of central directory signature
  ev.setUint16(4, 0, true); // Disk number
  ev.setUint16(6, 0, true); // Central dir disk
  ev.setUint16(8, entries.length, true); // Entries on disk
  ev.setUint16(10, entries.length, true); // Total entries
  ev.setUint32(12, centralDirSize, true);
  ev.setUint32(16, offset, true);
  ev.setUint16(20, 0, true); // Comment length

  const totalSize = offset + centralDirSize + eocd.byteLength;
  const output = new Uint8Array(totalSize);
  let cursor = 0;
  for (const part of localParts) {
    output.set(part, cursor);
    cursor += part.byteLength;
  }
  for (const part of centralParts) {
    output.set(part, cursor);
    cursor += part.byteLength;
  }
  output.set(eocd, cursor);
  return output;
}

export function buildZipBlob(entries: ZipEntry[]): Blob {
  const bytes = buildZipBytes(entries);
  return new Blob([toArrayBuffer(bytes)], { type: 'application/zip' });
}

/**
 * Assemble the standard directory layout ZIP:
 *   <pack_code>/
 *     ├── pack.json
 *     ├── cards.json
 *     └── cards/
 *           ├── <code>.<ext>
 *           └── <code>b.<ext>
 */
export function buildStandardExportZip(
  pack: StandardPackMeta,
  renderedCards: StandardRenderedCard[]
): { blob: Blob; filename: string; bytes: Uint8Array } {
  const rootDir = safeArchiveSegment(pack.code || pack.slug || pack.name, 'custom-pack');
  const allCardsJson: Record<string, any>[] = [];
  const entries: ZipEntry[] = [];

  for (const item of renderedCards) {
    if (Array.isArray(item.cards) && item.cards.length > 0) {
      allCardsJson.push(...item.cards);
    } else if (item.card) {
      allCardsJson.push(item.card);
    }
    if (item.images?.front && item.filenames?.front) {
      entries.push({
        path: `${rootDir}/cards/${item.filenames.front}`,
        data: dataUrlToBytes(item.images.front).bytes,
      });
    }
    if (item.images?.back && item.filenames?.back) {
      entries.push({
        path: `${rootDir}/cards/${item.filenames.back}`,
        data: dataUrlToBytes(item.images.back).bytes,
      });
    }
  }

  const headerEntries: ZipEntry[] = [
    {
      path: `${rootDir}/pack.json`,
      data: JSON.stringify(pack, null, 2),
    },
    {
      path: `${rootDir}/cards.json`,
      data: JSON.stringify(allCardsJson, null, 2),
    },
    ...entries,
  ];

  const bytes = buildZipBytes(headerEntries);
  return {
    bytes,
    blob: new Blob([toArrayBuffer(bytes)], { type: 'application/zip' }),
    filename: `${rootDir}.zip`,
  };
}

export function triggerBrowserDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    anchor.rel = 'noopener';
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

export function downloadDataUrl(dataUrl: string, filename: string): void {
  const { bytes, mime } = dataUrlToBytes(dataUrl);
  triggerBrowserDownload(new Blob([toArrayBuffer(bytes)], { type: mime }), filename);
}
