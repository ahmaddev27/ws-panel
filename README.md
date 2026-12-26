# Workspace

لوحة شخصية على سيرفرك: كل مشروع إله مجلد، وجلسة tmux، و Claude Code خاص فيه، وبتشتغل عليهم كلهم من الهاتف.

- **التركيب والاستخدام:** [HANDOFF.md](HANDOFF.md)
- **تركيبة الكود والقواعد:** [CLAUDE.md](CLAUDE.md)

```bash
npm ci
npm run build             # بيطلّع dist/ws.py
bash dev.sh               # جرّبها على جنب، على localhost:8790
python3 dist/ws.py setup  # ركّبها
```

الفحوصات داخل `test/` ممنوع تشتغل على سيرفر حي. شوف [test/README.md](test/README.md).

## الرخص

Preact و CodeMirror و Phosphor Icons (MIT)، وخطوط Geist و IBM Plex Sans Arabic (SIL OFL 1.1).
