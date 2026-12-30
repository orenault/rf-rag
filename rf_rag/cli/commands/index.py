"""Display file progress from the API, not an estimated percentage."""
import click
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

from rf_rag.cli.client import decode, request
from rf_rag.cli.i18n import tr
from rf_rag.index.url_source import validate_url


def index_command(kind: str, source: str, *, port=None, output=None, on_progress=None) -> str:
    result = _index(kind, source, port, on_progress)
    click.echo(tr("summary", keywords=result["keywords_indexed"], tests=result["testcases_indexed"]),
               file=output)
    click.echo(result["root"], file=output, color=False)
    return result["root"]


def _index(kind: str, source: str, port: int | None, on_progress=None) -> dict:
    if kind == "url":
        try:
            validate_url(source)
        except ValueError as exc:
            raise click.UsageError(str(exc)) from exc

    key = "url" if kind == "url" else "root"
    path = f"/index/{kind}?progress=true"
    with Progress(
        TextColumn("{task.description}"), BarColumn(), TextColumn("{task.fields[count]}"),
        TimeElapsedColumn(), transient=True,
        disable=on_progress is not None or not click.get_text_stream("stdout").isatty(),
    ) as progress:
        task = progress.add_task(tr("download" if kind == "url" else "scan"), total=None, count="")
        with request(path, port=port, body={key: source}, timeout=180) as response:
            for line in response:
                event = decode(line)
                if "error" in event:
                    raise click.ClickException(f"HTTP {event.get('status')}: {event['error']}")
                if "result" in event:
                    result = event["result"]
                    if not isinstance(result, dict) or not isinstance(result.get("root"), str):
                        break
                    if not all(isinstance(result.get(k), int)
                               for k in ("keywords_indexed", "testcases_indexed")):
                        break
                    return result
                phase = event.get("phase")
                if phase == "files":
                    current, total = event.get("current"), event.get("total")
                    if not isinstance(current, int) or not isinstance(total, int) or not 0 <= current <= total:
                        break
                    if on_progress:
                        on_progress(f"{tr(phase)} : {current}/{total}")
                    progress.update(task, description=tr("files"), completed=current, total=total,
                                    count=f"{current}/{total}")
                elif phase in ("scan", "download", "vectors"):
                    if on_progress:
                        on_progress(tr(phase))
                    progress.remove_task(task)
                    task = progress.add_task(tr(phase), total=None, count="")
                else:
                    break
    raise click.ClickException(tr("invalid_response"))
