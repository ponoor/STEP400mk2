# Documentation

Design documents for STEP400 r2 (mk2). The design documents are written in Japanese; public-facing documents (the repository README, datasheet links) are in English.

設計資料の索引。**資料の正本はこのリポジトリ**（claude.ai のプロジェクトに置いた資料は写し）。

| 文書 | 内容 |
|---|---|
| [plan.md](plan.md) | 全体構成の検討・検証プラン（フェーズ、ブロック別の検討項目、付録 A: ファームウェア作業からの知見） |
| [decisions.md](decisions.md) | 判断記録（D1〜）。決定と保留の一覧 |
| [requirements.md](requirements.md) | 要求仕様（Phase 1。主要な項目は 2026-12-11 に決定） |
| [architecture/](architecture/) | ブロック図、ピン割り当て表、電源ツリー、安全系の論理図（Phase 2） |
| [findings/](findings/) | 調査・検証の結果 |
| [references.md](references.md) | 参照元（R1・試作・Brake Board の設計データ、関連リポジトリ、ローカルの資料） |
| [datasheets.md](datasheets.md) | 主要部品のデータシートへのリンク |

## findings/

| 文書 | 内容 |
|---|---|
| [r1_schematic_phase0.md](findings/r1_schematic_phase0.md) | R1・proto_r4 の回路図から確かめた接続、PowerSTEP01 のデータシートで確かめた定格・SPI・STCK（Phase 0） |
| [r1_proto_r4_pcb_compare.md](findings/r1_proto_r4_pcb_compare.md) | R1 と proto_r4 の PCB の比較、proto_4 の USB 抜去の記録（Phase 0） |
| [kicad-import-audit-step400_r1.md](findings/kicad-import-audit-step400_r1.md) | R1 の Eagle→KiCad インポートの健全性調査 |
| [3d_models_kicad_import_library.md](findings/3d_models_kicad_import_library.md) | 現行 2 機種（STEP400 r1 / STEP800 r1）の 3D モデル化に向けた知見: STEP800 の取り込みの事前調査、ライブラリと 3D モデルの調達、作業の順序と要判断事項 |
| [3d_models_r1_plan.md](findings/3d_models_r1_plan.md) | 現行 2 機種の 3D モデル作成の作業計画と判断記録（M1〜、mk2 とは独立した作業） |
| [kicad_automation.md](findings/kicad_automation.md) | KiCad 操作の自動化の手段（kicad-cli、IPC API、SWIG、MCP サーバ）の調査 |
| [phase1_options_D13_D16_D1b.md](findings/phase1_options_D13_D16_D1b.md) | Phase 1 の判断材料: センサー電源（D13）、スイッチの応答時間（D16）、オープンループ追従の目標値（D1 (b)）、入力電圧 72 V の耐圧マージン。2026-12-11 に決定 |
| [r1_measurement_phase0.md](findings/r1_measurement_phase0.md) | R1 の実機計測: 電圧モードの相電流の不足（PWM のオン時間の欠け）と、USB 抜去の HardFault（VBUS 直結による 5 V・3.3 V の落ち込み）。mk2 への要件 |
| [phase2_buttons_devenv.md](findings/phase2_buttons_devenv.md) | Phase 2 の検討: 起動に関わるボタンを 1 個にする案（RUN のダブルタップで書き込みモード）と、開発環境（Arduino か pico-sdk か）の比較 |
| [phase3_power.md](findings/phase3_power.md) | Phase 3 の電源の検討: 回生（減速時の VS の上昇）の比較、PowerSTEP01 の VCC の案 A / B、100 V 級にするか |
| [phase3_parts.md](findings/phase3_parts.md) | Phase 3 の部品候補: 電源、安全系のロジック、MCU（RP2354B）、Ethernet（D8）、接地の方針（D9）、ゲートの確認 |
| [phase3_checks.md](findings/phase3_checks.md) | Phase 3 の要確認項目のデータシート確認（監視 IC を 3.08 V 品へ、逆接保護の損失、RP2354 の QSPI など） |
| [phase4_eval_kit.md](findings/phase4_eval_kit.md) | Phase 4 の評価セットの一覧と、インターロック試作の購入リスト |
| [phase4_test_plan.md](findings/phase4_test_plan.md) | Phase 4 の試験計画と配線表（Pico ↔ X-NUCLEO-IHM03A1 × 2、インターロックのブレッドボード） |

## 書き方の決まり

- 設計資料は日本語。対外的な文書（README、リリースの資料）は英語。
- 判断は `decisions.md` に番号付きで記録する。決定は人間が行う。
- 供給・取引先・見積・原価など社外秘の内容は書かない（非公開の `work/` に置く）。
