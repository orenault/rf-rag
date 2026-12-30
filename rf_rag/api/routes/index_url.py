from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, field_validator

from rf_rag.api.routes.index_local import index_events, index_response
from rf_rag.config.settings import Settings
from rf_rag.index.url_source import DownloadError, validate_url
from rf_rag.index.url_workspace import import_workspace


router = APIRouter(prefix="/index/url", tags=["index"])


class URLIndexRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str

    @field_validator("url")
    @classmethod
    def validate_source(cls, url: str) -> str:
        return validate_url(url)


def url_events(url: str) -> Iterator[dict]:
    yield {"phase": "download"}
    try:
        with import_workspace(url, Settings().url_cache_dir) as root:
            for event in index_events(root, require_content=True):
                if "result" in event:
                    result = event["result"]
                else:
                    yield event
    except DownloadError as exc:
        raise HTTPException(502, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(500, "Cannot write to the URL workspace cache.") from exc
    yield {"result": {"url": url, **result}}


@router.post("", summary="Index a public HTTPS RF source or ZIP", response_model=None)
def index_url(req: URLIndexRequest, progress: bool = False):
    return index_response(url_events(req.url), progress)
