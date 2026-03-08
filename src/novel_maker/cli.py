import os
import click
from pathlib import Path
from typing import List, Type, Dict, Any, Optional
from . import __version__

# --- Pydantic ---
from pydantic import BaseModel, Field

# --- 新しい Gemini SDK ---
from google import genai
from google.genai import types, errors

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ==========================================
# Schema-as-Prompt (構造化出力用のベーススキーマ定義)
# ※ extra='forbid' はSDKエラー回避のため使用しません
# ==========================================

class SceneDef(BaseModel):
    title: str = Field(description="シーン（章）のサブタイトル。簡潔に。")
    description: str = Field(description="このシーンで起きる具体的な出来事、登場人物の行動、心理的変化、描写のピークを詳細に記述してください。")

class EpisodeDef(BaseModel):
    episode_number: int = Field(description="話数（例: 1, 2, 3...）")
    title: str = Field(description="このエピソードのタイトル")
    scenes: List[SceneDef] = Field(description="このエピソードに含まれる3〜4つのシーン（章）の詳細な構成")

class PlotOutput(BaseModel):
    emotional_arc: str = Field(description="物語全体の感情アーク（登場人物の感情の変化や成長の軌跡、起伏）を詳細に定義してください。")
    episodes: List[EpisodeDef] = Field(description="物語全体を構成する3〜5話程度のエピソード群。各エピソードの繋がりを意識すること。")

class EpisodeContent(BaseModel):
    title: str = Field(description="執筆するエピソードのタイトル")
    body: str = Field(description=(
        "このエピソードの小説本文。プロットの該当話数の内容を詳細に描写してください。"
        "ガイドラインに従い、キャラクターの口調、心理描写、情景描写をリッチに行うこと。"
        "2000〜4000文字程度のボリューム感を持たせ、自然な形で改行や段落分けを行うこと。"
        "余計な解説やメタ的なコメントは一切含めず、純粋な小説本文のみを記述してください。"
    ))

# ==========================================
# 動的スキーマ生成ユーティリティ (ge3-json.py より移植)
# ==========================================

def with_merged_model_config(
    model_cls: Type[BaseModel],
    override_model_config: Dict[str, Any],
) -> Type[BaseModel]:
    """
    既存の model_config に override_model_config をマージした
    新しい BaseModel クラスを動的に生成して返す。
    ここでルートの description にコンテキストを注入する。
    """
    base_config = getattr(model_cls, "model_config", {}) or {}
    merged_config = {**base_config, **override_model_config}

    attrs = {
        "__module__": model_cls.__module__,
        "model_config": merged_config,
    }

    return type(
        f"{model_cls.__name__}WithMergedConfig",
        (model_cls,),
        attrs,
    )

# ==========================================
# ユーティリティ関数
# ==========================================

def get_gemini_client(api_key=None) -> genai.Client:
    key = api_key or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not key:
        raise click.ClickException("Google API Key is required.")
    return genai.Client(api_key=key)

def read_file(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")

def load_guidelines(provided_path: Optional[str] = None) -> str:
    """
    ガイドラインを読み込む。
    1. path が指定されている場合はそれを優先。
    2. 指定がない場合、カレントディレクトリの 'guidelines.md' を探す。
    3. それもなければパッケージ同梱の 'guidelines/guidelines.md' を使う。
    """
    if provided_path:
        path = Path(provided_path)
        if path.exists():
            return path.read_text(encoding="utf-8")
        # 明示的に指定されたのに存在しない場合はエラー
        raise click.ClickException(f"指定されたガイドラインファイルが見つかりません: {provided_path}")

    # デフォルトの場所をチェック
    local_default = Path("guidelines.md")
    if local_default.exists():
        return local_default.read_text(encoding="utf-8")

    # 同梱版をチェック
    bundled_default = Path(__file__).parent / "guidelines" / "guidelines.md"
    if bundled_default.exists():
        return bundled_default.read_text(encoding="utf-8")

    return ""

def get_safe_path(path: Path) -> Path:
    """存在しない別名を生成する (例: file.md -> file_1.md)"""
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    parent = path.parent
    counter = 1
    while True:
        new_path = parent / f"{stem}_{counter}{suffix}"
        if not new_path.exists():
            return new_path
        counter += 1
    return path # ここは到達しないはず

def save_file_safely(path_str: str, content: str) -> Path:
    """
    ファイルを安全に保存する。
    既に存在する場合は、上書きするか、別名で保存するか、キャンセルするかをユーザーに確認する。
    """
    path = Path(path_str)
    if not path.exists():
        path.write_text(content, encoding="utf-8")
        return path

    alt_path = get_safe_path(path)
    
    click.echo(f"\n警告: ファイル '{path.name}' は既に存在します。")
    choice = click.prompt(
        f"処理を選択してください\n"
        f"  [1] 別名で保存する (別名: {alt_path.name})\n"
        f"  [2] 上書きする\n"
        f"  [3] キャンセルする\n"
        f"選択してください",
        type=click.Choice(['1', '2', '3'], case_sensitive=False),
        default='1',
        show_choices=False
    )
    
    if choice == '1':
        alt_path.write_text(content, encoding="utf-8")
        return alt_path
    elif choice == '2':
        path.write_text(content, encoding="utf-8")
        return path
    elif choice == '3':
        raise click.Abort()
    return path # ここは到達しないはず

def format_novel_body(text: str) -> str:
    """
    小説の本文を整形する。
    空でない論理行の先頭が、開きカッコあるいはマークダウン、空白のどれでもない時には、
    全角空白を論理行の先頭に一つ追加する。
    """
    lines = text.splitlines()
    formatted_lines = []
    
    # 判定用の文字セット
    open_brackets = "「『（(［[<〈《【"
    markdown_chars = "#*-_"  # 一般的なマークダウン記号
    spaces = " 　\t"
    
    for line in lines:
        if not line: # 空行はそのまま
            formatted_lines.append(line)
            continue
            
        first_char = line[0]
        
        # ルールに基づいた判定
        if (first_char not in open_brackets and 
            first_char not in markdown_chars and 
            first_char not in spaces):
            formatted_lines.append("　" + line)
        else:
            formatted_lines.append(line)
            
    return "\n".join(formatted_lines)

# ==========================================
# CLI コマンド
# ==========================================

@click.group()
@click.version_option(__version__, "--version", "-V", prog_name="novel-maker")
def cli():
    """Gemini API (Structured Outputs) を使用した小説作成支援ツール"""
    pass

@cli.command()
@click.option("--output", default="guidelines.md", help="出力するガイドラインファイルのパス")
def init_guidelines(output):
    """パッケージ同梱の標準 guidelines/guidelines.md をカレントディレクトリにコピーします。"""
    bundled_default = Path(__file__).parent / "guidelines" / "guidelines.md"
    if not bundled_default.exists():
        raise click.ClickException("同梱のガイドラインファイルが見つかりません。")

    content = bundled_default.read_text(encoding="utf-8")
    path = Path(output)

    if path.exists():
        click.echo(f"\n警告: ファイル '{path.name}' は既に存在します。")
        if not click.confirm("上書きしますか？", default=False):
            click.echo("キャンセルしました。")
            return

    path.write_text(content, encoding="utf-8")
    click.echo(f"ガイドラインファイルを生成しました: {path}")

@cli.command()
@click.option("--api-key", help="Google API Key")
@click.option("--model", default="gemini-3-pro-preview", help="使用するモデル名")
@click.option("--setting", default="setting.md", help="設定ファイルのパス")
@click.option("--synopsis", default="synopsis.md", help="あらすじファイルのパス")
@click.option("--guidelines", help="ガイドラインファイルのパス (未指定時はカレントディレクトリまたは同梱版を使用)")
@click.option("--output", default="plot.md", help="出力プロットファイルのパス")
def generate_plot(api_key, model, setting, synopsis, guidelines, output):
    """setting.md と synopsis.md から plot.md を生成します。"""
    click.echo(f"プロットを生成中 (モデル {model} を使用)...")
    
    client = get_gemini_client(api_key)
    
    # ガイドラインの読み込み（フォールバック付き）
    gl_content = load_guidelines(guidelines)
    
    # 【重要】コンテキスト（設定・あらすじ等）をスキーマのルートdescriptionに埋め込む
    schema_description = f"""
お話を生成するための応答モデル。以下のガイドライン、設定、あらすじを読み込み、構成要件に従って詳細なプロットを出力してください。

<guidelines>
{gl_content}
</guidelines>

<setting>
{read_file(Path(setting))}
</setting>

<synopsis>
{read_file(Path(synopsis))}
</synopsis>
"""
    # 動的にスキーマクラスを生成（descriptionを注入）
    DynamicPlotOutput = with_merged_model_config(
        PlotOutput,
        {"json_schema_extra": {"description": schema_description}}
    )
    
    config = types.GenerateContentConfig(
        system_instruction="あなたは熟練の小説家です。",
        response_mime_type="application/json",
        response_schema=DynamicPlotOutput, # 動的生成したモデルを渡す
        temperature=0.7,
    )
    
    # ユーザープロンプト本文には最低限のトリガーだけを渡す（本文にコンテキストは入れない）
    try:
        response = client.models.generate_content(
            model=model,
            contents=["プロットを作成してください。"],
            config=config
        )
    except errors.ServerError as e:
        raise click.ClickException(f"Gemini API でサーバーエラーが発生しました。しばらく待ってから再試行してください。\n詳細: {e}")
    except KeyboardInterrupt:
        click.echo("\n^C")
        raise click.Abort()

    plot_data = response.parsed
    if not plot_data:
        print(f'{response=}')
        raise click.ClickException("Gemini API から有効な応答が返ってきませんでした。")
    
    # Markdown に変換して保存
    md_lines = [
        "# 全体の感情アーク",
        f"{plot_data.emotional_arc}\n",
        "# エピソード構成"
    ]
    for ep in plot_data.episodes:
        md_lines.append(f"## 第{ep.episode_number}話：{ep.title}")
        for i, scene in enumerate(ep.scenes, 1):
            md_lines.append(f"### シーン{i}：{scene.title}")
            md_lines.append(f"{scene.description}\n")
            
    saved_path = save_file_safely(output, "\n".join(md_lines))
    click.echo(f"プロットを生成しました: {saved_path}")

@cli.command()
@click.argument("n", type=int)
@click.option("--api-key", help="Google API Key")
@click.option("--model", default="gemini-3-pro-preview", help="使用するモデル名")
@click.option("--plot", default="plot.md", help="プロットファイルのパス")
@click.option("--setting", default="setting.md", help="設定ファイルのパス")
@click.option("--guidelines", help="ガイドラインファイルのパス (未指定時はカレントディレクトリまたは同梱版を使用)")
def generate_episode(n, api_key, model, plot, setting, guidelines):
    """plot.md の第N話を元に本文 (ep[N].md) を生成します。"""
    output_file = f"ep{n}.md"
    click.echo(f"第 {n} 話の本文を生成中 (モデル {model} を使用)...")
    
    client = get_gemini_client(api_key)
    plot_content = read_file(Path(plot))
    
    if not plot_content:
        raise click.ClickException(f"プロットファイル {plot} が見つかりません。先に generate-plot を実行してください。")

    # ガイドラインの読み込み（フォールバック付き）
    gl_content = load_guidelines(guidelines)

    # 【重要】プロット・設定などの情報をすべてスキーマのルートdescriptionに埋め込む
    schema_description = f"""
小説本文を生成するための応答モデル。
以下のガイドラインと設定を遵守し、全体プロットのうち「第 {n} 話」に該当する部分を執筆してください。

<guidelines>
{gl_content}
</guidelines>

<setting>
{read_file(Path(setting))}
</setting>

<plot>
{plot_content}
</plot>
"""
    # 動的にスキーマクラスを生成（descriptionを注入）
    DynamicEpisodeContent = with_merged_model_config(
        EpisodeContent,
        {"json_schema_extra": {"description": schema_description}}
    )

    config = types.GenerateContentConfig(
        system_instruction="あなたは熟練の小説家です。",
        response_mime_type="application/json",
        response_schema=DynamicEpisodeContent, # 動的生成したモデルを渡す
        temperature=0.9, 
    )
    
    # プロンプト本文はこれだけ
    try:
        response = client.models.generate_content(
            model=model,
            contents=[f"第 {n} 話の本文を書いてください。"],
            config=config
        )
    except errors.ServerError as e:
        raise click.ClickException(f"Gemini API でサーバーエラーが発生しました。しばらく待ってから再試行してください。\n詳細: {e}")
    except KeyboardInterrupt:
        click.echo("\n^C")
        raise click.Abort()

    ep_data = response.parsed
    if not ep_data:
        print(f'{response=}')
        raise click.ClickException("Gemini API から有効な応答が返ってきませんでした。")
    
    # 本文の整形（字下げルール適用）
    formatted_body = format_novel_body(ep_data.body)
    
    content = f"# 第 {n} 話：{ep_data.title}\n\n{formatted_body}\n\n"
    saved_path = save_file_safely(output_file, content)
    
    click.echo(f"第 {n} 話を生成しました: {saved_path}")

@cli.command()
@click.option("--setting", default="setting.md", help="設定ファイルのパス")
@click.option("--synopsis", default="synopsis.md", help="あらすじファイルのパス")
@click.option("--guidelines", help="ガイドラインファイルのパス (未指定時はカレントディレクトリまたは同梱版を使用)")
@click.option("--output", default="query.txt", help="出力するクエリファイルのパス")
def generate_query(setting, synopsis, guidelines, output):
    """対話式 LLM Chat へのメッセージとして使えるクエリを生成し、保存します。"""
    gl_content = load_guidelines(guidelines)
    setting_content = read_file(Path(setting))
    synopsis_content = read_file(Path(synopsis))

    # query.txt 用のテキストを作成
    query = f"小説を書いてください。\n\n"
    query += f"<guidelines>\n{gl_content}\n</guidelines>\n\n"
    query += f"<setting>\n{setting_content}\n</setting>\n\n"
    query += f"<synopsis>\n{synopsis_content}\n</synopsis>\n"

    saved_path = save_file_safely(output, query)
    click.echo(f"クエリを生成しました: {saved_path}")

if __name__ == "__main__":
    cli()