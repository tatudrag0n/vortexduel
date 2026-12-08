# VORTEX DUEL: OVERBLADE — REMASTERED EDITION

サイバー侍 1v1 アリーナアクション。プラズマコアを斬撃で打ち合い、相手を先に3ラウンド倒せば勝利。

**公開URL: https://vortexduel.mct-official.com/**

## モード

- **VS CPU** — 軌道予測・溜め斬撃・ジャストパリィを使う戦術AI（ROOKIE / VETERAN / MASTER）
- **2P LOCAL** — 1台のキーボードで対人戦
- **ONLINE VERSUS** — ルームコード方式のオンライン対戦（新規追加）

## オンライン対戦の仕組み

- Cloudflare Durable Objects の `DuelRoom`（ルームコードごとに1つ）が WebSocket を中継
- ホスト（P1）が決定論的60Hzシミュレーションを進行（ホスト権威方式）
- ゲスト（P2）は入力を送信しつつローカルでもシミュレーションを回し、ホストの30Hz状態スナップショットで補正
- FXイベント（斬撃・パリィ・必殺の音とエフェクト）はホストからゲストへ転送
- ping/pong で遅延を計測し、画面右上に表示

遊び方: 片方が「ルームを作る」→ 表示される6文字コードを相手に共有 → 相手がコードを入力して参加 → ホストが START DUEL。

## 操作

| | P1 (AZURE) | P2 (CRIMSON) |
|---|---|---|
| 移動 | WASD | 矢印キー |
| 斬撃（長押しで溜め） | J / Z | M / Num1 |
| パリィ | K / X | , / Num2 |
| ダッシュ | L / C | . / Num3 |
| 必殺（ゲージ100%） | U / V | / / Num4 |

オンラインでは両者とも P1 の操作系（WASD + J/K/L/U）を使います。モバイルはタッチ操作対応。

読み合い: 斬撃(SLASH) ＞ パリィ(PARRY) ＞ 読合(YOMI)。コアを打つと加速し、速度でダメージとティアが上がります。

## 構成 / デプロイ

- `public/index.html` — ゲーム本体（単一ファイル）
- `worker.js` — 静的配信 + `/ws` ルーム中継（Durable Objects）
- `wrangler.jsonc` — Cloudflare Workers 設定（カスタムドメイン `vortexduel.mct-official.com`）
- デプロイ: `python3 ~/workspace/deploy-vortexduel.py`（wrangler deploy）
- GitHub: https://github.com/tatudrag0n/vortexduel
