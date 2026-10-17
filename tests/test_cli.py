from csi.cli import FIVE_G_WARNING, build_parser

def test_warning_text_matches_spec():
    assert "not a working demo" in FIVE_G_WARNING
    assert "false-triggers" in FIVE_G_WARNING
    assert "--band 5g" in FIVE_G_WARNING

def test_up_parser_defaults_24g():
    args = build_parser().parse_args(["up"])
    assert args.band == "24g"
    assert args.sim is False
