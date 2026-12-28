// The entries of 《廣韻》 by character, from the tables of nk2028 in the package tshet-uinh (MIT, https://github.com/nk2028/tshet-uinh-js).
//
//     node make_guangyun.mjs <a folder whose node_modules has tshet-uinh>
//
// Writes guangyun.json.gz: {character: [[rhyme, 反切, 音韻地位, number of the 小韻, gloss], ...]}. The two entries that the tables take
// from 王三 are left out.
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
  if (entries.length) out[char] = entries.map((entry) => [entry.來源.韻目, entry.反切 ?? '', entry.音韻地位.描述, entry.來源.小韻號, entry.釋義.slice(0, 60)]);
}
writeFileSync('guangyun.json.gz', gzipSync(JSON.stringify(out), { level: 9 }));
console.log(Object.keys(out).length, 'characters');
