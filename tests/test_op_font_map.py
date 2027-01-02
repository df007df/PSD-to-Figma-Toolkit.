from psd2figma.op.prepare import select_font


def test_explicit_font_substitution_preserves_weight_and_source_precedence():
    default = {'family': 'Heiti SC', 'style': 'Medium', 'fontFile': None}
    mapping = {'MicrosoftYaHeiUI-Bold': {'family': 'Sarasa Gothic SC', 'style': 'Bold'}}
    selected, substituted = select_font('MicrosoftYaHeiUI-Bold', {}, default, mapping)
    assert selected['family'] == 'Sarasa Gothic SC' and selected['style'] == 'Bold'
    assert substituted
    exact = {'family': 'Microsoft YaHei UI', 'style': 'Bold', 'fontFile': '/font'}
    assert select_font('MicrosoftYaHeiUI-Bold', {'MicrosoftYaHeiUI-Bold': exact}, default, mapping) == (exact, False)
    assert select_font('Other', {}, default, mapping) == (default, True)
