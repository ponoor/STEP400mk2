# ブロック図とバス構成（案）

作成: 2026-12-13（Phase 2）
目的: MCU（RP2350B）と周辺のつながり、バスの分け方、割り込み、PIO・DMA・コアの役割を決める。Phase 2 のゲート「MCU のパッケージと主要なバス構成が決まること」のバス側。
関連: [`pin_assignment.md`](pin_assignment.md)（GPIO の番号）、[`power_tree.md`](power_tree.md)、[`safety_interlock.md`](safety_interlock.md)、[`../decisions.md`](../decisions.md)（D4〜D8、D10、D19）

根拠: PowerSTEP01 DS9836 Rev 8（SPI のタイミング Table 5、7.7.5 ステップクロックモード、7.11 UVLO_ADC、7.13 STBY、7.14 SW、11.2 のコマンド）、RP2350 Datasheet（9.4 の機能の表、PIO の `GPIOBASE`）。

## 0. 結論

| バス・資源 | つなぐもの | 方式 | 状態 |
|---|---|---|---|
| SPI0（GPIO 16〜19） | PowerSTEP01 × 4 | デイジーチェーン、CS 共通、4 MHz（上限 5 MHz） | D5 の提案: デイジーチェーン継続 |
| SPI1（GPIO 8〜11） | W5500 | 専用のバス、DMA、INTn で割り込み | D8 の提案: W5500 継続 |
| PIO0 | STCK × 4 | ステートマシン 4 本 | D1 |
| PIO1・PIO2 | 予備 | — | エンコーダには対応しない（D19） |
| I2C1（GPIO 6〜7） | I/O エキスパンダ（DIP、LED、読み返し） | 400 kHz | — |
| QSPI | フラッシュ（プログラムと設定の区画） | XIP | D10・D15 |
| USB | CDC（設定、ログ）、BOOTSEL | — | — |
| ADC | VS（GPIO 44）、VBUS（GPIO 45） | — | — |

- ドライバのバスは、ふだん状態を読みに行かない作りにする（FLAG は割り込み、スイッチは GPIO）。空いたバスの時間を STEP/DIR の方向の切り替えに使い、D1 の「反転 ≤ 100 µs（SPI の待ちを含む最悪値）」を満たす（2 章）。
- コアは 2 つに分ける: コア 1 = 制御（250 µs〜1 ms の周期、ドライバの SPI、STCK、スイッチ、HEARTBEAT）、コア 0 = 通信（Ethernet、USB、OSC、設定の保存）。

## 1. ブロック図

```mermaid
flowchart LR
  subgraph PWR["電源（power_tree.md）"]
    VIN["12〜72 V"] --> VS["VS"]
    VS --> V5["5V_BOARD"]
    VBUS["USB VBUS"] --> MUX["パワーマルチプレクサ"]
    V5 --> MUX --> V33["3V3"]
    V33 --> SUP["電圧監視 IC"]
  end

  subgraph MCU["RP2350B"]
    C1["コア 1: 制御"]
    C0["コア 0: 通信"]
    SPI0["SPI0"]
    SPI1["SPI1"]
    PIO0["PIO0: STCK × 4"]
    I2C1["I2C1"]
    ADC["ADC"]
    QSPI["QSPI"]
    USB["USB"]
  end

  SUP -- RUN --> MCU
  QSPI --- FLASH["QSPI フラッシュ<br/>プログラム＋設定の区画"]
  USB --- USBC["USB-C"]
  SPI1 --- W5500["W5500"] --- RJ45["マグジャック"]
  W5500 -- INTn --> MCU
  I2C1 --- EXP["I/O エキスパンダ<br/>DIP・LED・読み返し"]
  ADC --- VSDIV["VS・VBUS の分圧"]

  SPI0 --- D1["PowerSTEP01 #1"] --- D2["#2"] --- D3["#3"] --- D4["#4"]
  OSC16["16 MHz 発振器"] --> D1
  PIO0 -- "STCK（ゲート経由）" --> D1
  D1 -- "FLAG × 4" --> ILK
  D1 -- "SW（ホーム）" --- SWIN
  SWIN["スイッチ入力 × 8<br/>（D13 の入力回路）"] -- "LIMIT × 4・HOME × 4" --> MCU

  MCU -- "EM × 4・STBY・HEARTBEAT・FLT_CLR" --> ILK["インターロック<br/>（safety_interlock.md）"]
  ILK -- "FLAG_OR" --> MCU
  ILK -- "EM1〜4（インターロック後）" --> BRK["Brake Board 互換ヘッダ<br/>→ Brake Board（ブレーキの駆動）"]
  ILK -- "STBY（遅延付き）" --> D1
```

D1〜D4 の SPI はデイジーチェーン（MCU の MOSI → #1 SDI、#1 SDO → #2 SDI … #4 SDO → MCU の MISO）。STCK、FLAG、SW、ADCIN、STBY は 4 台それぞれ。図では #1 だけ描いた。

## 2. ドライバのバス（SPI0）

### 2.1 時間の見積もり

PowerSTEP01 は 1 バイトごとに CS を上げる（tdisCS ≥ 625 ns）。デイジーチェーン 4 台では、1 バイトの転送 = 32 ビット。

| 操作 | 転送 | 4 MHz | 5 MHz |
|---|---|---|---|
| 1 バイト（4 台分） | 32 ビット＋tdisCS | 8.6 µs | 7.0 µs |
| StepClock(DIR)（方向の切り替え） | 1 バイト | 約 9 µs | 約 7 µs |
| SetParam（1 バイトの値。KVAL など） | 2 バイト | 約 17 µs | 約 14 µs |
| GetStatus | 3 バイト | 約 26 µs | 約 21 µs |
| GetParam ABS_POS | 4 バイト | 約 35 µs | 約 28 µs |

ファームウェアの間の時間（CS の操作、DMA の起動）は含まない。評価セットで実測する（Phase 4）。

### 2.2 方向反転の遅れ（D1: ≤ 100 µs）

最悪 = 実行中の転送が終わるまで（最長の GetParam で約 35 µs）＋ StepClock(DIR)（約 9 µs）＋ PIO を逆方向で再開。約 45 µs で、100 µs に収まる見込み。そのための条件:
- 制御のコア（コア 1）だけがこのバスを使い、転送は 1 回ずつ短く区切る（長い一括転送の途中で待たせない）。
- PIO は、方向の切り替えの転送が終わってから逆方向のパルスを出す（順序の保証。D1 の必須）。パルスを止める → StepClock(DIR) → 再開、をコア 1 の 1 つの処理で行う。

### 2.3 状態の読み出しを減らす

- 異常は FLAG_OR の割り込みで知る（D6）。割り込みが来たら GetStatus を 1 回（4 台分）。ふだんの周期では読まない。
- ホームとリミットは GPIO の割り込みで知る（D16）。
- ステップクロックモードでは、ドライバは「止まっている」扱いで SPEED は 0（7.7.5）。位置は MCU が出したパルスの数で持つので、ABS_POS を毎周期読む必要はない（照合で時々読む）。
- 内部のモーションのコマンド（Run、Move、GoTo など、OSC の互換で残す）を使う軸は、従来どおり状態を読む。周期は従来（5 ms）より短くできるが、ステップクロックの軸と同じバスなので、方向の切り替えを優先する順番にする。

### 2.4 SW（ホーム）とステップクロックモード

SW の立ち下がりで HardStop がかかる（SW_MODE = 0、7.14）のは、ドライバ自身がモーションを実行しているとき。ステップクロックモードでは「止まっている」扱いなので、SW では止まらないと考えられる（要確認。Phase 4 で試す）。ステップクロックの軸は、HOME の GPIO の割り込みで MCU が STCK を止める（D16 で HOME を MCU にも引いた理由）。

### 2.5 STCK のゲート

STCK は PIO が出すので、CPU が止まってもパルスが出続ける（`pin_assignment.md` 1.1 の H0）。STCK を HEARTBEAT_OK との AND を通してドライバに入れ、CPU が止まったらパルスも止める（[`safety_interlock.md`](safety_interlock.md)）。

## 3. Ethernet（SPI1）

- W5500 専用のバス。SPI のクロックは 25〜33 MHz を目標に、配線（短く、ダンピング 22〜33 Ω、GND の面）と評価セットで決める（W5500 と RP2350 の上限は要確認）。
- 送受信は DMA。INTn（GPIO 12）の割り込みで受信と送信の完了を受ける。SEND を出したらすぐ戻る非同期の送信にする（引き継ぎ 3 章。ARP の待ちで処理を止めない）。
- W5500 を継続するか（D8）は、この構成のまま評価セットで割り込みと非同期の送信を確かめてから決める。別のチップにする場合は ARP の挙動を比べる（`plan.md` 3.4）。

## 4. その他のバス・資源

- I2C1: 16 ビットの I/O エキスパンダ 1 個（電源投入時に全入力になる品種）。DIP スイッチ（ID、起動時に読む。全部オンで初期値の起動、`requirements.md` 7 章）、LED、インターロック後のブレーキ信号の読み返し × 4、インターロックの状態。安全に関わる出力は載せない。
- QSPI: フラッシュ 1 個。プログラム（A/B の 2 区画にするかは Phase 3）と設定の区画。RP2354B（2 MB 内蔵）にするなら外付けなし。
- ADC: VS（補償の自動調整、UVLO の前兆）、VBUS（USB の接続）。
- PowerSTEP01 の ADCIN: リミットを GPIO に移したので空く。VS の分圧をつなぐと、UVLO_ADC（約 1.16 V 相当で立つ、7.11）がドライバ側の VS の低下の検出になる。ALARM_EN の ADC UVLO を有効にすれば FLAG → ラッチでブレーキを掛けられる（[`safety_interlock.md`](safety_interlock.md) 3 章）。

## 5. 割り込み・コア・DMA・PIO

| 割り込み | 入力 | 優先度（案） | コア |
|---|---|---|---|
| FLAG_OR | GPIO 23（立ち下がり） | 最高 | 1 |
| LIMIT1〜4、HOME1〜4 | GPIO 36〜43（両エッジ） | 最高 | 1 |
| 制御の周期 | タイマ（250 µs〜1 ms） | 高 | 1 |
| SPI0 の DMA 完了 | — | 高 | 1 |
| RESET_REQ | GPIO 5 | 中 | 1 |
| W5500 INTn | GPIO 12 | 低 | 0 |
| SPI1 の DMA 完了 | — | 低 | 0 |
| USB | — | 低 | 0 |

- コア 1 のハンドラ、HEARTBEAT のトグル、フォルトのハンドラは RAM に置く（設定の保存でフラッシュが止まっても動く。D15）。
- HEARTBEAT は、コア 1 の制御の周期の終わりに、コア 0 も動いていること（コア 0 が更新するカウンタ）を確かめてからトグルする。どちらのコアが止まってもブレーキが掛かる。
- PIO: PIO0 = STCK × 4（全軸同時 500 kHz 必須、1 MHz 設計。エッジの時刻 ≤ 0.1 µs）。PIO1・PIO2 = 予備。命令メモリ（各 32 命令）に STCK の方式が収まるかは評価セットで確かめる。
- DMA: SPI0（送受信）、SPI1（送受信）、PIO0 の FIFO（速度の更新）で 6〜8 チャンネル（RP2350 は 16）。

## 6. 未確定・要確認

- D5: デイジーチェーンの継続でよいか（2 章の時間で D1 を満たす見込み）。個別 CS は GPIO が残っていない。
- D8: W5500 継続（評価セットで確認後）。
- ステップクロックモードでの SW の HardStop（2.4）。
- 開発環境（D4 の残り: Arduino か Pico SDK か）。コアの分け方と RAM への配置は Pico SDK のほうが直接書ける。
- 予備の GPIO 8 本（0〜3、28〜31）を Brake Board 互換のヘッダの空きに出すか、テストポイントにするかは Phase 5 でコネクタと一緒に決める。
