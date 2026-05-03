# Screenshot Placeholders

For the hackathon demo, the frontend uses screenshot names such as:

- `login.png`
- `dashboard.png`

If real PNG/JPG files are added here and referenced in the job input, PortPilot keeps local Pillow metadata extraction and can optionally use Gemini/OpenRouter vision when `ENABLE_AI_VISION=true`.

The MVP never requires paid OCR or heavy local OCR dependencies. If images are missing, filename-based fallback still works and the reports state the limitation.
