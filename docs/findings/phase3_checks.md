# Phase 3 の要確認項目のデータシート確認

作成: 2026-12-14（評価部品が届くまでの準備 4）
目的: `phase3_parts.md`・`phase3_power.md`・`phase4_test_plan.md` で「要確認」とした項目のうち、データシートで確かめられるものを確かめる。確かめられなかったものは、どこで確かめるかを書く。

## 1. 結果の一覧

| # | 項目 | 結果 | 出典 | 設計への影響 |
|---|---|---|---|---|
| 1 | PowerSTEP01 の CS の High 時間 tdisCS | 最小 625 ns。SPI の最大 5 MHz、tsetCS・tholCS は 30 ns | DS9836（work/datasheets の 2026 年版）Table 5 | 評価用ファームは 1 µs で足りる（コメントを修正） |
| 2 | ADCIN の UVLO_ADC の更新 | ADCIN は PWM の周波数 fS で標本化。UVLO_ADC は STATUS のフラグで、**ブリッジは止めない**。しきい値 1.05〜1.16〜1.35 V | DS9836 7.11、8.5 | `safety_interlock.md` 3 章の経路（ALARM_EN ビット 4 → FLAG → ラッチ）は成り立つ。遅れは PWM の周期の程度（電圧モード）。電流モードでの fS は要確認 |
| 3 | R1 の VCCVAL・UVLOVAL | 製品のファームウェアは CONFIG のこの 2 ビットを設定していない → リセット値（CONFIG = 0x2C88）の **VCCVAL = 0（7.5 V）、UVLOVAL = 0（低）** のまま。ほかのビットの設定でライブラリがこの 2 ビットを書き換えない前提（ライブラリの実装は要確認） | DS9836 11.1 のレジスタの一覧（CONFIG のリセット値）、製品ファームウェアの `src/utils.cpp` | `phase3_power.md` 2 章の比較（案 A は VCC 7.5 V）と合う。案 B（9 V、UVLOVAL 低）は R1 と同じ UVLO の組で、ゲートの電圧だけ上がる |
| 4 | 100 V の降圧で 12 V 入力から 9 V を保てるか（LM5164） | 保てる見込み。最小オフ時間 50 ns（典型）で、ほぼ 100 % のデューティまで動く。300 kHz で 12 V → 9 V はオン 2.5 µs・オフ 0.83 µs。導通の降下を見込んで入力 約 9.3 V まで | LM5164 データシート（TI） | 12 V −10 %（10.8 V）から逆接保護の降下を引いても余裕がある。SCT2A23 は回路図の段階で同じ確認をする |
| 5 | 3.3 V の監視 IC と W5500 の動作下限 | W5500 の VDD は 2.97〜3.63 V。TLV803S（2.93 V）のしきい値は 2.87〜2.99 V なので、**W5500 の範囲外（2.87〜2.97 V）でリセットされない場合がある**。TLV803E には 3.08 V 品（TLV803EA30、±2 % で 3.02〜3.14 V、遅延 200 ms、オープンドレイン）がある | TLV803 データシート Table 5-1、TLV803E データシート、W5500 データシート 1.0.5 | **監視 IC は TLV803EA30 を第一候補に変える**（JLCPCB の在庫は未確認）。3.3 V の降圧の下限（±2 % なら 3.23 V）との間は 約 90 mV。降圧の精度とリップルは回路図の段階で確認 |
| 6 | W5500 の SPI クロックとリセット | 保証は 33.3 MHz（設計上は 80 MHz、高速では波形の乱れのおそれ）。モード 0 と 3。RSTn は 500 µs 以上 Low、PLL のロックは 1 ms 以内 | W5500 データシート 1.0.5 | `block_diagram.md` 3 章の目標 25〜33 MHz は保証の範囲内。評価用ファームの 25 MHz・リセット 1 ms は合う |
| 7 | 逆接保護の P-MOSFET（WSF45P10）の損失 | RDS(on) は VGS −10 V で 44 mΩ（典型）／55 mΩ（最大）、−4.5 V で 47／58.5 mΩ。RθJA 62.5 °C/W（TO-252）。高温で 1.5 倍とすると 83 mΩ → **3 A で 0.7 W、5 A で 2.1 W、10 A で 8.3 W** | WSF45P10 データシート（Winsok） | 5 A を超える入力電流では TO-252 の 1 個では熱が厳しい。入力電流の最大値（4 軸の合計）を決めてから、RDS(on) の小さい 100 V の P-MOSFET（並列も）か、別の方式にするかを Phase 5 で決める（回生を電源に戻せる性質は残す） |
| 8 | RP2354 の QSPI のピン | 内蔵 2 MB で外付けのフラッシュは不要。QSPI のピンに 2 個目のメモリ（フラッシュか PSRAM）を足せ、チップセレクトは XIP_CS1n（GPIO 0 など）。BOOTSEL のボタン（パッド）は、内蔵フラッシュでも QSPI_SS に 1 kΩ でつなぐ | Hardware design with RP2350（RP-008280-DS-2）、RP2350 データシート 1 章（GPIO の機能の表） | BOOTSEL のパッドは QSPI_SS ＋ 1 kΩ（D14 のとおり）。GPIO 0 はデバッグ UART の TX に割り当てているので、PSRAM を足すなら GPIO 8・19・47 の XIP_CS1n を使う（予備の GPIO 47 が候補）。内蔵フラッシュの書き換え回数は未確認 |

## 2. 確かめられなかったもの

| 項目 | 理由 | どこで確かめるか |
|---|---|---|
| X-NUCLEO-IHM03A1 の回路（重ねたときに共有する信号、R3〜R8 の設定、VDD の取り方、FLAG・BUSY のプルアップ、SW の端子、VCC の測定点） | UM1910 の文章では回路図のつながりが読み取れない。BOM では R3・R8 が 0 Ω、R4〜R7 が未実装（1 枚で使う設定）、10 kΩ が 4 個（R16〜R19、用途は不明） | ボードが届いたら、テスターの導通で確かめてから配線する（`phase4_test_plan.md` 4 章の 1） |
| 74HC123・74LVC1G123 の K（パルス幅の係数） | 74LVC1G123 のデータシートでは K は VCC に対するグラフだけで、数値が読めない。Rext の最小は VCC ≥ 3 V で 1 kΩ | ブレッドボードで実測（T7）。本番の部品は任意の変換基板で実測 |
| PCA9555 の電源投入時の状態 | 今回は未確認 | 回路図の段階 |
| PowerSTEP01 の RDS(on) の VCC 依存（7.5 V・9 V） | データシートに 15 V の値しかない | Phase 4 で IHM03A1 の VCC を変えて測るか、Phase 7 の試作で |
| 電流モードでの ADCIN の標本化の周期 | データシートは fS = PWM の周波数とだけ書いている | Phase 4 で UVLO_ADC の遅れを測る |

## 3. 出典

- PowerSTEP01 DS9836（`work/datasheets/powerstep01_NewVersion2026.pdf`）
- [LM5164 データシート（TI）](https://www.ti.com/lit/ds/symlink/lm5164.pdf)
- [TLV803 データシート（TI）](https://www.ti.com/lit/gpn/TLV803)、[TLV803E データシート（TI）](https://www.ti.com/jp/lit/gpn/tlv803e)
- [W5500 データシート 1.0.5（WIZnet）](https://www.mouser.com/datasheet/2/443/Wiznet_W5500_DS_1%200%205-1212109.pdf)
- [WSF45P10 データシート（Winsok）](https://atta.szlcsc.com/upload/public/pdf/source/20171122/C148443_15113334419261134088.pdf)
- [Hardware design with RP2350](https://pip-assets.raspberrypi.com/categories/1214-rp2350/documents/RP-008280-DS-2-hardware-design-with-rp2350.pdf)
- [SN74LVC1G123 データシート（TI）](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)
- [UM1910（X-NUCLEO-IHM03A1）](https://www.st.com/resource/en/user_manual/um1910-getting-started-with-the-high-power-stepper-motor-driver-expansion-board-based-on-powerstep01-for-stm32-nucleo-stmicroelectronics.pdf)
- 製品のファームウェア `ponoor/step-series-universal-firmware` の `src/utils.cpp`（ドライバの設定）
