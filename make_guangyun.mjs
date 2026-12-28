// The entries of 《廣韻》 by character, from the tables of nk2028 in the package tshet-uinh (MIT, https://github.com/nk2028/tshet-uinh-js).
//
//     node make_guangyun.mjs <a folder whose node_modules has tshet-uinh>
//
// Writes guangyun.json.gz: {character: [[rhyme, 反切, 音韻地位, number of the 小韻, gloss], ...]}. The two entries that the tables take
// from 王三 are left out. One character stands on each line, so that a reader need not hold the whole table in objects.
import { writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { gzipSync } from 'node:zlib';

const { 資料 } = createRequire(resolve(process.argv[2], 'package.json'))('tshet-uinh');
const chars = new Set();
for (const place of 資料.iter音韻地位()) for (const entry of 資料.query音韻地位(place)) chars.add(entry.字頭);
const out = {};
for (const char of [...chars].sort()) {
  const entries = 資料.query字頭(char).filter((entry) => entry.來源?.文獻 === '廣韻');
  if (entries.length) out[char] = entries.map((entry) => [entry.來源.韻目, entry.反切 ?? '', entry.音韻地位.描述, entry.來源.小韻號, entry.釋義.slice(0, 60).replace(/[\uD800-\uDBFF]$/, '')]);
}
writeFileSync('guangyun.json.gz', gzipSync(`{\n${Object.entries(out).map(([char, entries]) => `${JSON.stringify(char)}:${JSON.stringify(entries)}`).join(',\n')}\n}\n`, { level: 9 }));
console.log(Object.keys(out).length, 'characters');
