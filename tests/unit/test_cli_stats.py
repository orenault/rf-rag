from rf_rag.cli.stats import show_stats


class DummyClient:
    def get(self, path):
        assert path == "/stats"

        class DummyResponse:
            def json(self):
                return {
                    "standard_libraries": {
                        "count": 11
                    }
                }

        return DummyResponse()


def test_show_stats_prints_output(capsys):
    client = DummyClient()

    show_stats(client)

    out = capsys.readouterr().out.lower()
    assert "rf-rag statistics" in out
    assert "standard libraries" in out
    assert "11" in out
