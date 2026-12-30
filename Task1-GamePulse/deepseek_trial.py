"""One opt-in LangGraph run on synthetic excerpts only. No database or player data."""
import os
from urllib.error import HTTPError,URLError
from deepseek_key import read_key
from workflow import llm
from graph import run


def main():
    os.environ.update(GP_PROVIDER="deepseek",GP_MODEL="deepseek-flash",
                      LANGSMITH_TRACING="false",LANGCHAIN_TRACING_V2="false")
    if not read_key():
        raise SystemExit("Run deepseek_key.py setup first.")
    if input("Synthetic test only, up to 5 paid API calls. Continue? [y/N] ").lower()!="y":
        return
    evidence={
        "P1":{"text":"Ranked queue times feel much longer since the patch."},
        "P2":{"text":"排位等待太久，希望能显示预计排队时间。"},
        "P3":{"text":"My casual games still start quickly."},
        "O1":{"text":"本周已完成例行维护，更新内容包括界面调整。"}
    }
    try:
        draft=run(evidence,llm,trace=lambda stage,status: print(f"[{stage}] {status}",flush=True))
    except HTTPError as e:
        raise SystemExit(f"HTTP {e.code}") from None
    except (URLError,TimeoutError):
        raise SystemExit("Network request failed.") from None
    except ValueError as exc:
        raise SystemExit(f"FAIL: {exc}") from None
    except (KeyError,TypeError,AttributeError) as exc:
        raise SystemExit(f"FAIL: response schema ({type(exc).__name__})") from None
    print("PASS: synthetic workflow, attempts:",draft["attempts"])
    for field in ("title","angle","risk"):
        print(field,draft[field])


if __name__=="__main__":
    main()
