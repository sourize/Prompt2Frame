# Prompt2Frame

Describe an animation in a sentence, get a video. Then ask for changes.

![Cards for a browser, a DNS server and a web server, joined by arrows, from one of the example films](frontend/public/og.png)

It works like a chat. Your prompt is a message and the film is the reply. The words of your message brighten as their part of the film plays. While a film is being drawn, you see the newest real frame, not a spinner. "Make the lines purple" changes the last film.

A language model writes a [Manim](https://www.manim.community) script for the sentence. That script is code nobody has read, written because a stranger asked for it. Running it safely is most of the work here.

## How a film is made

1. **Write.** A model on Groq plans the film and writes the script. It works with a small [drawing kit](backend/src/kit.py): labelled cards, arrows that stop at the edges, bars, trees, charts, captions, outdoor scenery and 144 icons. Models are good at deciding what to show and poor at coordinates, so the kit does the coordinates. For eight subjects models draw badly, such as neural networks, search trees and rockets, a short [worked pattern](backend/src/recipes.py) goes along with the sentence.
2. **Check.** `check.py` parses the script and allows only listed names, attributes and syntax.
3. **Rehearse.** The script runs once at 6 frames a second without drawing anything. This finds crashes in about a second. It also finds pictures that stand still, text on top of text and shapes outside the frame, and works out how to frame the picture so it fills the screen.
4. **Draw.** The script runs again at 1920x1080 and 30 frames a second, straight into one video encoder. Frames are sent to the browser as they are drawn.
5. **Look.** A second model, one that can see, gets four moments of the finished film and the sentence. If something is clearly wrong, the film is made once more with that note.

A script that fails at any step goes back to the writer with the reason, up to twice. The visitor sees the reason too. If the second version does not work out, the first one is shown.

The script calls `cue("...")` with the words each step shows, which is how the words of your message get their timing. The browser asks for progress every 600 ms. Asking for the same sentence again returns the same film and costs nothing.

## Running code nobody has read

There are two walls. Each is tested without relying on the other.

**Before it runs:** an allowlist over the parsed code. A script can use Manim shapes and animations, `np`, `math` and `random`, and nothing it was not given. It cannot import anything else, touch a name that starts with an underscore, open a file, or call `eval`. Size and number limits apply.

**While it runs:** a separate process that gives things up before it sees the script.

| It cannot | Because |
| --- | --- |
| Read an API key | It starts with an empty environment, and the server's memory and `/proc` entry are closed to it |
| Use the network | seccomp refuses sockets |
| Start a program | seccomp refuses `fork` and `exec`, and the image has no compiler, curl or git |
| Read or write other files | Landlock allows system libraries and its own job folder |
| Run for ever or fill the disk | Limits on CPU, memory, file size and open files, plus a two minute clock |

The process handles one film and is thrown away. If either lock is missing, nothing is drawn. Landlock depends on the host's kernel, so the owner can choose to go without it by setting `ALLOW_NO_LANDLOCK=1`. `/health` shows which locks are on.

`tests/test_lockdown.py` tries 17 attacks from inside. With the walls removed, 16 of them succeed. With them, none do.

**Around it:** the browser only talks to `api/studio.js`, which forwards four exact routes and keeps every token on the server. Each visitor gets 5 films in 10 minutes and 10 a day. The queue holds 6. The server stops calling models after 250 calls a day. Films are kept for a day.

### What this replaced

The first version searched the script for forbidden words and ran it with the server's own environment. A script that read `/proc/self/environ` through numpy passed that check, and the API key came back in the error message. That was reproduced with a fake key before the rewrite.

## How well it works

The first table is from `tests/bench.py`: 12 fixed sentences against the real models, on 2 CPUs and 2 GB of memory. It was measured **before** the drawing kit, the worked patterns and the look at the end were added. The full run has not been repeated since, because it uses a large part of a day's free quota.

| | December 2026, before the kit |
| --- | --- |
| Came back as a film | 12 of 12 |
| On the first script | 9 of 12 |
| Middle wait, sentence to film | 13.7 seconds |
| Showed the right thing, judged by eye | 9 of 12 |

What is known about the current version comes from single runs of harder sentences, looked at by eye. Diagrams, sorting and searching improved most. Films now take longer, often 20 to 40 seconds, because they are larger and are checked at the end. The backup model is clearly weaker than the first one.

There is no fair "before" to compare with. The first version asked for a model that Groq has since switched off, so today it makes nothing.

## Run it

You need Docker, Node 22 or newer, and a free [Groq key](https://console.groq.com/keys).

```sh
cd backend
cp .env.example .env          # then put your key in .env
docker build -t prompt2frame .
docker run --rm -p 7860:7860 --env-file .env prompt2frame
```

```sh
cd frontend
npm ci
npm run dev
```

The render process needs Linux on x86-64, so the backend runs in Docker even in development.

### Tests

```sh
cd frontend && npm run lint && npm test && npm run build
```

The backend tests run inside the production image. The exact command is in [check.yml](.github/workflows/check.yml), and none of them call a model.

## Deploy

**Backend.** Any host that runs a Docker container on x86-64 will do. It was built for a Hugging Face Space, and `backend/` is the whole Space. Set `GROQ_API_KEY` and `PROXY_SECRET` as secrets. Then open `/health`: `ok` must be `true`, and `walls` shows which locks are on.

**Frontend.** On Vercel, with `frontend` as the root directory.

| Variable | For |
| --- | --- |
| `PROXY_SECRET` | The same long random string as the backend. Without it, all visitors share one limit |
| `HF_TOKEN` | Only if the Space is private. A read token for that Space |
| `BACKEND_URL` | Only if the backend is not the default Space |

Do not start any of these names with `VITE_`. Vite would allow them into the public bundle.

## Limits worth knowing

- The models still get some films wrong, geometry most of all. The look at the end catches many of those, not all.
- One film is drawn at a time, and jobs live in memory. A restart forgets them.
- The free Groq quota is 200,000 tokens a day for each model. That is roughly 40 scripts a day from the best model and 40 to 50 from its backup, for all visitors together.
- Scripts have no LaTeX. Maths is written with Unicode.
- A sleeping free host takes a minute or more to wake. The page says so and sends the sentence when it is up.

## Layout

```
backend/src/check.py      what a script may contain
backend/src/lockdown.py   what the render process gives up
backend/src/stage.py      the render process: rehearsal, critic, drawing
backend/src/kit.py        the ready-made parts scripts draw with
backend/src/recipes.py    worked patterns for hard subjects
backend/src/writer.py     the instructions, the writers and the reviewer
backend/src/jobs.py       the queue, retries and word timing
backend/src/app.py        routes and limits
frontend/api/studio.js    the only way in from the browser
frontend/src/             the page
```

MIT licence. The [Geist](https://vercel.com/font) typeface is under the SIL Open Font Licence. The icons are from [Phosphor](https://phosphoricons.com), MIT licence.
