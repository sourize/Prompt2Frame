---
title: Prompt2frame Backend
emoji: 🎬
colorFrom: blue
colorTo: red
sdk: docker
app_port: 7860
---

# Prompt2Frame backend

Turns a sentence into a short Manim film. See the [main README](https://github.com/sourize/Prompt2Frame) for how it works.

Needs one secret, `GROQ_API_KEY`. `PROXY_SECRET` is recommended. `/health` says whether the render process is locked down.
