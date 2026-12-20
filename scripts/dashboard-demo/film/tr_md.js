// Writes the film's Turkish: demo-out/dashboard-film.tr.md, each part's title,
// what it shows and every caption in Turkish with the time it is shown in that
// part's video (after its title card). The times come from record.js.
"use strict";
const fs = require("fs");
const path = require("path");
const { PARTS } = require("./captions");

const OUT = path.resolve(process.env.OUT || "demo-out");
const CARD = Number(process.env.CARD_SECONDS || 3);
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

const lines = [
  "# Veritabanından Superset panosuna: film (Türkçe metin)",
  "",
  "Film İngilizcedir; bu dosya her bölümün başlığını, ne gösterdiğini ve ekrandaki her altyazının",
  "Türkçesini, bölümün videosundaki zamanıyla verir. Her bölüm",
  `${CARD} saniyelik bir başlık kartıyla başlar. Dosyalar: \`dashboard-film.mp4\` (hepsi) ve`,
  "`dashboard-film-0N-<bölüm>.mp4`.",
  "",
];
let total = 0;
for (const [i, part] of PARTS.entries()) {
  const name = `${String(i + 1).padStart(2, "0")}-${part.slug}`;
  const timing = JSON.parse(fs.readFileSync(path.join(OUT, "film", `${name}.json`), "utf8"));
  lines.push(`## ${i + 1}. ${part.title.tr}`, "");
  lines.push(`\`dashboard-film-${name}.mp4\`, birleşik filmde ${clock(total)} itibarıyla. ${part.about.tr}`, "");
  lines.push("| Zaman | Altyazı |", "|---|---|");
  for (const { key, at } of timing.shown) {
    if (key) lines.push(`| ${clock(at + CARD)} | ${part.lines[key].tr} |`);
  }
  lines.push("");
  total += CARD + timing.length;
}
fs.writeFileSync(path.join(OUT, "dashboard-film.tr.md"), lines.join("\n"));
console.log(path.join(OUT, "dashboard-film.tr.md"));
