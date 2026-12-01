from pod_desk.providers.free.edgar import docs_url


def test_docs_url_from_rule_498_legend():
    text = ("Before you invest, you may want to review the Fund's prospectus. You can find the prospectus and other "
            "information about the Fund online at www.example-funds.com/literature. You can also get this information "
            "at no cost by calling 1-800-000-0000. See https://www.sec.gov/ for filings.")
    assert docs_url(text) == "https://www.example-funds.com/literature"
    assert docs_url("only https://www.sec.gov/cgi-bin here") is None
    assert docs_url("online at https://funds.example.com/docs/ABC.") == "https://funds.example.com/docs/ABC"
