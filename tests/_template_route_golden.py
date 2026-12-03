"""Ticket 24 compatibility contract: pre-change compose_prompt snapshots.

Captured from the untouched 0.2.59 working tree (before any ticket-24 edit)
using the project venv. ``compose_prompt`` output for every factory intent is
hashed byte-for-byte; the compatibility gate asserts the new template_route
fallback reproduces these exact bytes. This is a baseline snapshot, NOT a value
derived from the implementation the gate is meant to check.
"""

GOLDEN = {
    'general.freeform': ('e2a1c9ed2a7329164c3ccfcb591b47c714e8b0c66e0fa1829da2039c1d27f67e', 'freeform', ['title', 'answer', 'sections']),
    'chem.legacy': ('de8b3786b36c7fffdf834f791c908c492caff3f2049c81af97222cb4b3b681cb', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),
    'chem.naming': ('a9cbdfeb5fc73713bf489fc559acfe93dd699cd712177fcb7dff3ee84a3648a1', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),
    'chem.reaction': ('87e1945445c063bf47bee56f671e29dfbdac313b9c2666412c6a8b20adcadd51', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),
    'chem.compare': ('166b4d42b7362f39d4482b8b92bc672b92fe39289253bd0618b4f3194491e047', 'chem_substance', ['title', 'symbol', 'micro', 'macro', 'bridge', 'safety', 'uses']),
    'zh.legacy': ('d2ab460677efce1c38cfbc6ac7870e61d98a49ed393a80106804ce8f8e4aa235', 'chinese', ['title', 'type', 'identification', 'definition', 'usage_criteria', 'failure_conditions', 'neighbors', 'operations', 'examples', 'anchors']),
    'zh.rewrite': ('e04c6c72075ed88a6ca5262c3f4a498a0b325f2332dd357c4f28268f7338e88d', 'chinese', ['title', 'type', 'identification', 'definition', 'usage_criteria', 'failure_conditions', 'neighbors', 'operations', 'examples', 'anchors']),
    'zh.paragraph': ('c11dafa4d7c6001adf16afce1b4e105bdbd4c4f88ee3f430a8c0b4ec6d9eb83b', 'chinese_paragraph', ['title', 'thesis', 'conclusion', 'structure', 'premises', 'assumptions', 'key_points', 'anchors']),
    'zh.question': ('757c20ab7b8b62ba64b42dbced797a3a8b43e9f0edb07cf9707fb013f03db4c4', 'chinese_question', ['title', 'answer', 'evidence', 'key_points', 'caveats']),
    'zh.sentence': ('9fc074e2e4af1b19a54a90693b944e880cd5239d644c36dac547c66e3053fa17', 'chinese_sentence', ['title', 'meaning', 'concepts', 'relations', 'structure', 'style', 'pitfalls']),
    'code.legacy': ('4abaa81c1583e2f2ddd866f0ef710a4138d897909c7c8b497f37e44016fa1eb6', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),
    'code.rewrite': ('2940ef6e82281116eb7d5142d3be2af518b688b6a7e087c3ad7dae91e3596a39', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),
    'code.complexity': ('74102eb99f9a048e5930c68d54e6c4cb3432b0dac65d0bd15e3b5495fa03ac9c', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),
    'code.comments': ('e40d869b7e73ab1f6beba7938af7107f9a6c2ae6a5be1bdc9156ee27fe51169d', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),
    'code.tests': ('018af4e914c2b7de70692f012b10a1c3b53a9c549671b9f788d9f0b9eaa84b97', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),
    'code.security': ('4426efee8b846e6fc0588c237af0376a47e142d86965951748353e841b02fc73', 'code', ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example', 'anchors']),
    'en.phrase.legacy': ('09cad7b0019c65f3edfe934e2d61b542ac948849302bb4c7a251718ab492eab0', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),
    'en.phrase.register': ('d33607aa32998b9aa8d0e3344a0f64ccd8a31056f6ff8cdcc75ab3a808f4d641', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),
    'en.phrase.culture': ('374eb816b83f959b641380f9a6c4dd89b0d9bed4b309c48c53647fa592fb3766', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),
    'en.phrase.trap': ('d7c5d429a810b334e4aee90bf56a67b805cfea841e031872f38ad36dd76f719b', 'english_phrase', ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples']),
    'en.legacy': ('9754f0d0e279beb60497815f8ae4111b645d08c5cbd993b6d618bf2d4acdf5ef', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),
    'en.read': ('10ef0c6bdb8e19d7b9b6caa7084908e442c4725fbe7bd3752966635e9783a249', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),
    'en.synonyms': ('cf655d8d90410ece2b9626918f85dce68bcf134dee542169663d3f38b4dad211', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),
    'en.spelling': ('678838c02ff682580ef7fd39862b23c5319786e69f292942298a44fdc8c6fd76', 'english_word', ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip']),
    'general.explain': ('1bbf57924397c70fdf2914f1bb5a579fb522b706811d5f0624032cf790559f42', 'general', ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats']),
    'general.analogy': ('0beb4a531559748aefd3b88a7c85bc3645d6b1c90c5214d09b35072973efe17d', 'general', ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats']),
    'general.counterintuitive': ('008502557571fa68d2e7112480397535bab21d47d2a18905ad5db592d1ddd9d6', 'general', ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats']),
    'image.annotate': ('001d9629b4a27cefb88912d038117d86fd5dcb9e676beaba7fc5161e08be6205', 'image', []),
    'image.explain': ('83767a545e9733c13d8ee9935c4732619158a9ab74b8dff29424a195912a465d', 'image', []),
    'image.ocr': ('0c53381780734dbc59f9e37a9bf1c8027ecbc8ad8ca490256d5a62b1948a3382', 'image', []),
    'image.table': ('b1ead36a4ca3e7b09a97f96832a2fefe2bda007e51c6125d60fa271e30bb74a6', 'image', []),
    'math.legacy': ('2e313877d78ff5ea9645a6c8ee2fece267641dc7a4d1b943198cf35a714bf6a2', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'math.read': ('417d0c39e3a7cdf6e7a686c6d553247da3f42aee1612b117b9c5af42c51458e1', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'math.derive': ('73ad85e61e61e5a928f4a34f717fd59bb1da2ae4d512eb3a011a49dc38ffbdf5', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols', 'key_points']),
    'math.dimension': ('16a965d0f6f7bd0105b57aee9eec9c25f06661f9028f035f5ed6ea9810e8c28c', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'math.transforms': ('466e419a844bc9a750d5d4b9c7eed2ee3c3263f86dd4cadf7cc2c4e6c8e54016', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'math.numeric': ('b58371a421d73a8a9edd6788fad97b0788104825cc3ff7b7be0d5171d7dc0eef', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'math.intuition': ('91b1ffffa40f4e8b7dba7ae6f6404013e440154aa7fdec9250dd085bf76b258b', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'math.generalize': ('0ef67e27f40ca786ba6c10fb8a78a2393474b26516593aec991fbd849fff5d4c', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'physics.distinguish': ('bf08b2b4619bd40ccf3ca3896e48da8c88eb2c5cfd8349ccbe973abe3c961d4b', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
    'physics.evidence': ('926fa0a35893b3ee7587b06bdcedda232e35944497c0d2ce51f2aec48be4e868', 'latex', ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols']),
}
