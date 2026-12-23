# Prompt2Frame

Describe an animation in a sentence, get a video. Then ask for changes.

![A cube opened into its six faces, from one of the example films](frontend/public/og.png)

It works like a chat. Your prompt is a message and the film is the reply. The words of your message brighten as their part of the film plays. While a film is being drawn, you see the newest real frame, not a spinner. "Make the lines purple" changes the last film.

A language model writes a [Manim](https://www.manim.community) script for the sentence. That script is code nobody has read, written because a stranger asked for it. Running it safely is most of the work here.

## How a film is made

1. **Write.** The backend asks a model on Groq for a script. The script calls `cue("...")` with the words each step shows, which is how the words get their timing. If one model is out of free quota, the next one is asked.
2. **Check.** `check.py` parses the script and allows only listed names, attributes and syntax.
3. **Rehearse.** The script runs once at 6 frames a second without drawing anything. This finds crashes in about a second, and gives the exact length. It also finds pictures that stand still, labels on top of each other and shapes outside the frame.
4. **Repair.** Any of those goes back to the model with the reason, up to twice. The visitor sees that reason too.
5. **Draw.** The script runs again at 1280x720 and 30 frames a second, straight into one video encoder. Frames are sent to the browser as they are drawn.

The browser asks for progress every 600 ms. Asking for the same sentence again returns the same film and costs nothing.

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

`tests/test_lockdown.py` tries 16 attacks from inside. With the walls removed, 15 of them succeed. With them, none do.

**Around it:** the browser only talks to `api/studio.js`, which forwards four exact routes and keeps every token on the server. Each visitor gets 5 films in 10 minutes and 25 a day. The queue holds 6. The server stops calling models after 250 calls a day. Films are kept for a day.

### What this replaced

The first version searched the script for forbidden words and ran it with the server's own environment. A script that read `/proc/self/environ` through numpy passed that check, and the API key came back in the error message. That was reproduced with a fake key before the rewrite.

## How well it works

`tests/bench.py` runs 12 fixed sentences against the real models, on 2 CPUs and 2 GB of memory.

| | December 2026 |
| --- | --- |
| Came back as a film | 12 of 12 |
| On the first script | 9 of 12 |
| Middle wait, sentence to film | 13.7 seconds |
| Showed the right thing, judged by eye | 9 of 12 |

This is one run, and models vary: the run before it, with a slightly older prompt, gave 11 films, 8 of them right. The wording for follow-up messages has changed since, and that was only tried by hand. The three weak films were a muddled triangle proof, a Pythagoras title sitting on a square, and a cube that opened and then closed again.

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

Hugging Face refuses plain binary files in a push, and the fonts are binary. Once, inside `backend/`:

```sh
git lfs install --local
echo "*.ttf filter=lfs diff=lfs merge=lfs -text" >> .git/info/attributes
```

**Frontend.** On Vercel, with `frontend` as the root directory.

| Variable | For |
| --- | --- |
| `PROXY_SECRET` | The same long random string as the backend. Without it, all visitors share one limit |
| `HF_TOKEN` | Only if the Space is private. A read token for that Space |
| `BACKEND_URL` | Only if the backend is not the default Space |

Do not start any of these names with `VITE_`. Vite would allow them into the public bundle.

## Limits worth knowing

- The models get geometry wrong sometimes. The rehearsal catches broken films, not wrong ones.
- One film is drawn at a time, and jobs live in memory. A restart forgets them.
- The free Groq quota allows roughly one or two films a minute.
- Scripts have no LaTeX. Maths is written with Unicode.
- A sleeping free host takes a minute or more to wake. The page says so and sends the sentence when it is up.

## Layout

```
backend/src/check.py      what a script may contain
backend/src/lockdown.py   what the render process gives up
backend/src/stage.py      the render process: rehearsal, critic, drawing
backend/src/writer.py     the prompt and the models
backend/src/jobs.py       the queue, retries and word timing
backend/src/app.py        routes and limits
frontend/api/studio.js    the only way in from the browser
frontend/src/             the page
```

MIT licence. The [Geist](https://vercel.com/font) typeface is under the SIL Open Font Licence.
