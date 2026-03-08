# Novel Maker (小説生成支援ツール)

Gemini API (Structured Outputs) を使用して、美少女キャラクターや二次創作等に特化した小説生成プロンプトエンジニアリングを支援するCLIツールです。
設定ファイル (`setting.md`)、あらすじ (`synopsis.md`)、およびガイドライン (`guidelines.md`) を読み込み、プロットの生成から各エピソードの本文生成までを強力にサポートします。

## 概要

`google-genai` パッケージと `pydantic` の Schema-as-Prompt を活用し、長編小説を「プロット構築」と「エピソード執筆」の2段階に分けて破綻なく生成させることが可能です。

## 必要要件

- Python 3.9 以上
- Google Gemini API Key
  - 推奨モデル: `gemini-3-pro-preview` / `gemini-2.5-pro` など

## インストール

1. 本リポジトリをクローンまたはダウンロードします。
   ```bash
   git clone https://github.com/vtns/novel_maker.git
   cd novel_maker
   ```

2. 開発モードとしてパッケージをインストールします。これにより、`novel-maker` コマンドがグローバルまたは仮想環境内で利用可能になります。
   ```bash
   pip install -e .
   ```

3. 環境変数の設定
   ルートディレクトリに `.env` ファイルを作成し、ご自身のAPIキーを記載してください。
   ```env
   GEMINI_API_KEY=AIザA...（あなたのAPIキー）
   ```

## クイックスタート

インストール完了後、以下の手順でサンプルを動かすことができます。

```bash
cp samples/setting.md .
cp samples/synopsis.md .
# コマンドとして実行可能
novel-maker generate-plot
```

## 使い方

このツールは `novel-maker` コマンドを提供します。

### コマンド一覧

| コマンド | 内容 |
| :--- | :--- |
| `init-guidelines` | 標準的な `guidelines.md` をカレントディレクトリに作成します。 |
| `generate-plot` | 設定とあらすじから、全話の構成案（プロット）を生成します。 |
| `generate-episode N` | プロットの第N話を元に、小説本文を執筆します。 |
| `generate-query` | チャットAI（ChatGPT/Gemini等）に貼り付けて使えるプロンプト一式を出力します。 |

---

### 各コマンドの詳細

#### 1. ガイドラインの初期化 (`init-guidelines`)
```bash
novel-maker init-guidelines
```
執筆のルールや文体を定義する `guidelines.md` を作成します。必要に応じて内容を編集してください。

#### 2. プロットの生成 (`generate-plot`)
```bash
novel-maker generate-plot
```
`setting.md` と `synopsis.md` を読み込み、全体の構成案を `plot.md` として出力します。

#### 3. エピソードの生成 (`generate-episode`)
```bash
novel-maker generate-episode 1
```
`plot.md` の第1話の内容に基づき、小説本文を `ep1.md` に出力します。

#### 4. チャット用クエリの生成 (`generate-query`)
```bash
novel-maker generate-query
```
対話型のLLM（ブラウザ版のGemini、ChatGPT、Claudeなど）にそのまま貼り付けられるクエリを `query.txt` に出力します。
自分で細かく指示を加えながら対話的に執筆したい場合に便利です。

---

## 🚀 ベストプラクティス

より効率的かつ高品質な小説制作のための推奨構成です。

### 1. コマンドとしての利用
`pip install -e .` を実行することで、どこからでも `novel-maker` コマンドを呼び出すことができます。プロジェクトごとにディレクトリを分けて管理している場合、そのディレクトリ内で即座に執筆を開始できます。

### 2. 「人間によるレビューと修正」を挟む
AIに丸投げするのではなく、以下のワークフローを推奨します。
1. `generate-plot` を実行する。
2. 生成された `plot.md` をテキストエディタで開き、**納得のいかない箇所を自分で書き換える**。
3. 修正した `plot.md` をもとに `generate-episode` を実行する。
AIはプロットの内容を厳格に守ろうとするため、プロット段階で面白さを担保することが重要です。

### 3. プロジェクトごとのディレクトリ管理
小説ごとに専用のディレクトリを作成し、そこに `setting.md` と `synopsis.md` を配置してください。
```text
my-novel-project/
├── .env           (APIキー)
├── setting.md     (世界観・キャラ設定)
├── synopsis.md    (あらすじ・要望)
├── guidelines.md  (文体や禁忌事項)
├── plot.md        (生成されたプロット)
└── ep1.md ...     (各話本文)
```

### 4. `guidelines.md` による文体の制御
セリフの癖、特定の用語の使用頻度、描写のトーン（例：三人称、倒叙、官能描写の有無など）は `guidelines.md` に集約してください。全エピソードの生成でこのファイルが参照されるため、一貫性を保つことができます。デフォルトのガイドラインは、`init-guidelines` で取得できます。

### 5. Gitによるバージョン管理
`plot.md` や各話の本文 (`ep*.md`) を書き換えた際の変化を追跡できるよう、`git init` してコミットを残しておくことをお勧めします。AIによる再生成で良い結果が出なかったときに、過去のバージョンに戻すのが容易になります。

## 動作の仕組み (Schema-as-Prompt)

このプログラムでは、Pydanticを用いて定義された構造化スキーマ（`PlotOutput`, `EpisodeContent`）に対して、動的にコンテキスト（テキストデータ）をルートの `description` に流し込む `with_merged_model_config` ユーティリティを使用しています。
これにより、プロンプトテキストとスキーマ制約がGemini APIに渡され、一貫性のある高品質な出力が得られます。

## ライセンス

[MIT License](LICENSE)
