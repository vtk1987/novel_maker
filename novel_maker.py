import sys
import os

# src フォルダを sys.path に追加して、src/novel_maker/cli.py をインポート可能にする
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'src')))

from novel_maker.cli import cli

if __name__ == "__main__":
    cli()
