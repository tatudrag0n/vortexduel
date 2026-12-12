#!/usr/bin/env python3
"""Round 19: inappropriate-name blocking.
Server: cleanName() normalizes (case, kana, leetspeak, separators) and
replaces NG names with RONIN — covers leaderboard, matchmaking, public
rooms. Client: same check on name input with a toast, so the player
knows instead of silently becoming RONIN.
"""
import pathlib

root = pathlib.Path(__file__).parent

NG_JS = """
const NG_NAME_WORDS = [
  'ちんこ','ちんぽ','まんこ','きんたま','ふぐり','くりとりす','ぱいずり','ふぇら','おなにー',
  'ざーめん','せっくす','あなる','れいぷ','ちかん','ろりこん','ぺどふぃりあ','えろ',
  'しね','死ね','ころす','殺す','きちがい','きち○い','がいじ','かたわ','めくら','つんぼ',
  'にがー','くろんぼ','はんかくさい',
  'fuck','shit','bitch','dick','pussy','cock','cunt','whore','slut','porn','rape','anal','sex',
  'nigger','nigga','faggot','retard','chink','kike','spic','wetback','tranny','hentai','ecchi',
];
function normalizeNameForCheck(s) {
  return String(s || '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60))
    .replace(/[0@]/g, 'o').replace(/1/g, 'i').replace(/3/g, 'e')
    .replace(/4/g, 'a').replace(/5\\$/g, 's').replace(/7/g, 't')
    .replace(/[^a-z0-9\\u3040-\\u30ff\\u4e00-\\u9fff]/g, '');
}
function isNgName(name) {
  const n = normalizeNameForCheck(name);
  if (!n) return false;
  return NG_NAME_WORDS.some((w) => n.includes(normalizeNameForCheck(w)));
}
"""

# ---------------------------------------------------------------- worker.js
p = root / "worker.js"
t = p.read_text()
def patch(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:80])
    t = t.replace(old, new)

patch("""function cleanName(name) {""",
NG_JS.strip() + """

function cleanName(name) {""")

patch("""function cleanName(name) {
  return String(name || "").replace(/[<>&"']/g, "").trim().slice(0, 16) || "RONIN";
}""",
"""function cleanName(name) {
  const s = String(name || "").replace(/[<>&"']/g, "").trim().slice(0, 16);
  if (!s || isNgName(s)) return "RONIN";
  return s;
}""")
p.write_text(t)
print("worker ok")

# ---------------------------------------------------------------- index.html
p = root / "public" / "index.html"
t = p.read_text()

patch("""      let myName = localStorage.getItem('vd_name') || '';""",
NG_JS.strip().replace("const NG_NAME_WORDS", "const NG_NAME_WORDS") + """
      let myName = localStorage.getItem('vd_name') || '';
      if (isNgName(myName)) myName = '';""")

# validate at both places myName is read from the input
assert t.count("myName = nameInput.value.trim().slice(0, 16);") == 2
t = t.replace("myName = nameInput.value.trim().slice(0, 16);",
"""myName = nameInput.value.trim().slice(0, 16);
          if (isNgName(myName)) { myName = ''; nameInput.value = ''; showToast('その名前は使えません', true); }""")
p.write_text(t)
print("index ok")
