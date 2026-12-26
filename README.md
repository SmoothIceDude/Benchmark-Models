# Benchmark-Models

## Step 1: Set up Claude Code

[Claude Code](https://code.claude.com) is Anthropic's command-line coding agent. These steps are for Ubuntu with bash.

1. Install `curl`, which downloads the installer:

   ```bash
   sudo apt install curl
   ```

2. Install Claude Code:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. If the installer says `~/.local/bin` is not in your `PATH`, add it:

   ```bash
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
   ```

4. Check that it works. This should print a version number:

   ```bash
   claude --version
   ```

5. Create a project folder and start Claude Code in it:

   ```bash
   mkdir -p ~/claude-test
   cd ~/claude-test
   claude
   ```

   The first time, follow the prompts to finish setup.

### Troubleshooting

**`claude: command not found`**

Open a new terminal, or run `source ~/.bashrc`, then try again. If it still fails, repeat step 3.

**`command not found` right after pasting a command**

If you see `^[[200~` before the command or `~` after it, the terminal added extra characters when you pasted. Press Ctrl+C, then paste again or type the command.

## Step 2: Run the model

This project uses **Qwen 3.6 35B-A3B**. It has 35 billion parameters but uses only about 3 billion for each token, so it can run at a usable speed even when part of it is in system memory.

1. Install [Ollama](https://ollama.com/download), which downloads and runs local models:

   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   ```

2. Download the model (about 23 GB):

   ```bash
   ollama pull qwen3.6:35b-a3b
   ```

3. Start it. `--verbose` shows the speed in tokens per second after each answer:

   ```bash
   ollama run qwen3.6:35b-a3b --verbose
   ```

4. While it is loaded, check how much is running on the GPU from another terminal:

   ```bash
   ollama ps
   ```

### Memory

| Graphics card | What to expect |
|---|---|
| RTX 4090 (24 GB) | Most of the model fits, but some may move to system memory |
| RTX 4080 (16 GB) | Tested: about 75 tokens per second on short answers with an 8,192-token context |

Have at least 32 GB of system memory. Close other programs that use the graphics card before benchmarking.

### Other local models

These models can also run on an RTX 4090 (24 GB of video memory). The last column shows whether they also fit on a 16 GB card such as the RTX 4080.

Sizes are the default downloads in the [Ollama library](https://ollama.com/library), checked in December 2026. A model needs a few GB more than its download size while running, and longer contexts need more still.

| Model | Good for | Size | Fits 16 GB? |
|---|---|---|---|
| `qwen3.8:27b` | General use, coding | 18 GB | No |
| `muse-glimmer-1.5:30b` | Coding, agents, images | 19 GB | No |
| `gemma4:31b` | General use, reasoning, images | 19 GB | No |
| `glm-4.7-flash` | General use | 19 GB | No |
| `qwen3-coder:30b` | Coding | 19 GB | No |
| `nemotron-3.5-lightning:30b` | Agents | 19 GB | No |
| `deepseek-r1:32b` | Reasoning | 20 GB | No |
| `laguna-xs-2.1` | Coding | 20 GB | No |
| `gemma4:26b` | General use, images | 16 GB | No |
| `devstral-small-2:24b` | Coding | 15 GB | Tight |
| `gpt-oss:20b` | Reasoning, agents | 14 GB | Yes |
| `phi4:14b` | General use | 9.1 GB | Yes |
| `deepseek-r1:14b` | Reasoning | 9.0 GB | Yes |
| `gemma4:12b` | General use, images | 7.7 GB | Yes |
| `granite4.2:8b` | Tool use, document search | 5.3 GB | Yes |

Models marked "No" or "Tight" can still run on a 16 GB card, but part of the model moves to system memory, which is slower.

`flint-1.1` (24 GB) is left out because it leaves little or no room for context on a 24 GB card.

## Step 3: Free up resources by turning off the desktop

Ubuntu Server uses fewer resources than Ubuntu Desktop because it has no graphical interface. That leaves more video memory and system memory for the model. You can get nearly the same result on Ubuntu Desktop by starting it in text mode, without reinstalling.

Measured on the test computer (Ubuntu 26.04, RTX 4080, 61 GB of system memory) with the desktop, Firefox and Claude Desktop open and no model loaded:

| Resource | In use |
|---|---|
| Video memory | 581 MB of 16,376 MB |
| System memory | About 3.9 GB |

Video memory matters most, because every part of the model that fits on the graphics card runs faster.

### Turn the desktop off

This keeps the desktop installed, so you can undo it. Save your work first, because the computer will restart:

```bash
sudo systemctl set-default multi-user.target
sudo reboot
```

Log in with your username and password at the text prompt. Claude Code and Ollama both work there. Web browsers and Claude Desktop do not.

Check how much video memory is in use:

```bash
nvidia-smi
```

### Turn the desktop back on

```bash
sudo systemctl set-default graphical.target
sudo reboot
```

### Optional: connect from another computer

Install the SSH server on this computer:

```bash
sudo apt install openssh-server
```

Then, from another computer on the same network, replace the username and address with your own (`hostname -I` shows the address):

```bash
ssh username@192.168.1.50
```

### Removing the desktop completely

Uninstalling the desktop mainly saves disk space. Once it is turned off, it is no longer using video memory, so uninstalling it should not make the model noticeably faster. For a permanent setup with no desktop, a fresh install of [Ubuntu Server](https://ubuntu.com/download/server) is cleaner than removing the packages by hand.

## Step 4: Let a chief of staff pick the model

`chief.py` sends each request to a small "chief of staff" model, which decides which model should answer and says why.

| Role | Model | Used for |
|---|---|---|
| Chief of staff | `granite4.2:3b` | Choosing who answers |
| Fast | `gemma4:e2b` | Quick facts and one-line answers |
| Simple | `gemma4:12b` | Emails, summaries, short explanations |
| Complex | `qwen3.6:35b-a3b` | Code, math, planning, detailed analysis |

Download the models (about 38 GB in total):

```bash
ollama pull granite4.2:3b
ollama pull gemma4:e2b
ollama pull gemma4:12b
ollama pull qwen3.6:35b-a3b
```

Ask one question, or run it with no question to chat:

```bash
python3 chief.py "What is the capital of Japan?"
python3 chief.py
```

To choose the model yourself, add `--role fast`, `--role simple` or `--role complex`. To see the choice without an answer, add `--route-only`.

### Dashboard

The dashboard shows which models are picked, why, and how fast they answer:

```bash
python3 dashboard.py
```

Then open http://localhost:8765. It only accepts connections from the same computer. Your requests are saved in `~/.local/share/chief/decisions.jsonl`, outside this folder. Delete that file to clear the history.

### If models crash on the graphics card

On the test computer (RTX 4080, driver 620.73.04, Ollama 0.40.25), Ollama's default CUDA 13 mode crashed with a "segmentation fault". CUDA 12 mode worked. To switch to it:

```bash
sudo mkdir -p /etc/systemd/system/ollama.service.d
printf '[Service]\nEnvironment="OLLAMA_LLM_LIBRARY=cuda_v12"\n' | sudo tee /etc/systemd/system/ollama.service.d/cuda12.conf
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

## Step 5: Track tasks with Kanboard

[Kanboard](https://kanboard.org/) is a free ticket board that runs on your own computer.

1. Install Docker:

   ```bash
   sudo apt install docker.io
   ```

2. Start Kanboard. It only accepts connections from this computer, and starts again after a restart:

   ```bash
   sudo docker run -d --name kanboard --restart unless-stopped -p 127.0.0.1:8080:80 -v kanboard_data:/var/www/app/data -v kanboard_plugins:/var/www/app/plugins kanboard/kanboard:v1.2.60
   ```

3. Open http://localhost:8080 and log in with username `admin` and password `admin`. Change the password straight away.

4. In Kanboard, open **Settings**, then **API**, and copy the API token. Then create the board and its first tickets:

   ```bash
   python3 kanboard_setup.py
   ```

### How tickets are managed

- **Ticket number:** Kanboard numbers each ticket in the order it is created (#1, #2, #3).
- **Priority:** P1 is the most urgent and P4 can wait. New tickets start at P3.
- **Columns:** Backlog, Ready, In progress, Testing, Validate, Done. Tasks in Validate are finished and waiting for you to check.
- **What to do next:** take the lowest P number in Ready. If two match, take the lower ticket number.
- **Limit:** keep one ticket in progress at a time, and move it to Done only after it has been tested.

## Step 6: Chat with the model in your browser

`chat.py` is a chat page for Qwen 3.6 35B-A3B. It keeps your past chats so you can pick them up later, and can turn a conversation into a Kanboard task.

1. Save your Kanboard API token (Kanboard: **Settings**, then **API**). This is only needed once, or after you reset the token:

   ```bash
   python3 chat.py --kanboard-token
   ```

2. Start the page, then open http://localhost:8770:

   ```bash
   python3 chat.py
   ```

Ask for a task in your own words. If details are missing, the model asks for them. Once it has enough, a form appears where you can edit the task. Nothing is sent to Kanboard until you click **Create task**. New tasks go in Backlog.

The page only accepts connections from the same computer. Chats are saved in `~/.local/share/chief/chats.db` and the token in `~/.config/chief/kanboard_token`, both outside this folder.

The model can also read your board. Try "Are my projects organized?" or "What should I do next?" It checks for missing descriptions or priorities, overdue or stuck tasks, duplicate titles, urgent tasks left in Backlog, and more than one task in progress. It can't move or change existing tasks.

## Step 7: Manage models in containers

A container keeps a model and everything it needs separate from the rest of the computer. This step installs:

- **[Portainer](https://www.portainer.io/)**, a web page for starting, stopping and watching containers. It can also manage Docker on other computers.
- **Gemma 4 12B** in its own container, using the graphics card.

Run this as yourself, not with `sudo`. It asks for your password, downloads about 12 GB and ends with a test:

```bash
bash containers/setup.sh
```

Then open https://localhost:9443. Your browser will warn about the certificate, because Portainer made its own. That is expected at this address.

Portainer asks for a one-time setup token. This shows it:

```bash
sudo docker logs portainer 2>&1 | grep setup_token= | tail -1
```

Copy the part after `setup_token=` into the page and create a password of at least 12 characters. You have 5 minutes from when the script finishes. If Portainer says it timed out, run `sudo docker restart portainer`, reload the page and get the token again.

| What | Address |
|---|---|
| Portainer | https://localhost:9443 |
| Gemma 4 in a container | http://localhost:11435 |
| Ollama installed on Ubuntu | http://localhost:11434 |

Both only accept connections from the same computer. Portainer has full control of Docker, so use a strong password.

Add another model to the container:

```bash
sudo docker exec gemma ollama pull gemma4:e2b
```

To run a model in a container of its own, copy the `gemma` section in `containers/compose.yaml`, change its name, port and volume, then run `sudo docker compose -f containers/compose.yaml up -d`.

**The models share one graphics card.** A 16 GB card can't hold Qwen and Gemma 4 12B together, so whichever loads second runs partly from system memory and is slower. The container releases the card after 5 minutes without use. To release Qwen straight away, run `ollama stop qwen3.6:35b-a3b`.

## Step 8: Use the models over the internet

This gives your models a web address such as `https://api.yourdomain.com`, protected by tokens. It works with apps that accept an OpenAI-style address. A Cloudflare Tunnel makes the connection, so no router ports are opened.

1. **Get a domain on Cloudflare.** Create a free account at https://dash.cloudflare.com, then buy a domain there. If you already own one elsewhere, add it to Cloudflare and change its nameservers to the ones Cloudflare gives you. That moves the whole domain, so first check that Cloudflare copied every DNS record, or its website and email can stop working. Turn off DNSSEC at the old company before you change them.
2. **Run the setup** as yourself, not with `sudo`, using your own address:

   ```bash
   bash api/setup.sh api.yourdomain.com
   ```

3. **Create a token** for each device or app. It is shown once:

   ```bash
   python3 api/api.py token my-laptop
   ```

Try it from any computer:

```bash
curl https://api.yourdomain.com/v1/chat/completions \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"model": "gemma4:12b", "messages": [{"role": "user", "content": "Hello"}], "stream": true}'
```

In an app, set the base URL to `https://api.yourdomain.com/v1` and use your token as the API key. The models are `qwen3.6:35b-a3b`, `gemma4:12b` and `gemma4:e2b`.

| To do this | Run |
|---|---|
| List tokens | `python3 api/api.py tokens` |
| Stop a token working | `python3 api/api.py revoke my-laptop` |
| See who used it, without prompts | `journalctl -u chief-api -n 50` |
| Take it off the internet | `sudo systemctl disable --now chief-tunnel` |
| Put it back | `sudo systemctl enable --now chief-tunnel` |

- **Keep tokens private.** Anyone with one can use your computer's models. Don't put them in code or on GitHub.
- **Use `"stream": true`.** Cloudflare drops a request after about two minutes of silence, and a large model can take longer than that to load. Streaming avoids this.
- **Limits:** two answers at once, 8192 tokens per answer and 8 MB per request. Change them at the top of `api/api.py`, then run `sudo systemctl restart chief-api`.
- **Privacy:** Cloudflare handles the encryption for your address, so it is able to see the traffic. Prompts and answers aren't logged on this computer.
- Your computer has to be on and awake.

## Step 9: Put a public chat page on your domain

This puts a chat page for Qwen 3.6 35B-A3B at your main address, such as `https://yourdomain.com`. **Anyone can use it without signing in**, and it runs on your graphics card. Do Step 8 first.

```bash
bash site/setup.sh yourdomain.com
```

This **replaces** whatever `yourdomain.com` and `www.yourdomain.com` show now, so first write down their records in Cloudflare under **DNS > Records**. The API from Step 8 keeps its own address and tunnel. The setup also restarts Ollama and fixes it missing the graphics card when the computer starts from a slow drive.

| To do this | Run |
|---|---|
| Take it offline | `sudo systemctl disable --now chief-site-tunnel` |
| Put it back | `sudo systemctl enable --now chief-site-tunnel` |
| See how busy it is, without messages | `journalctl -u chief-site -n 50` |

- **It is separate from your own chat page.** It can't reach your saved chats, your Kanboard or the rest of your home folder.
- **Limits:** 6 questions a minute and 60 a day per visitor, 1000 a day in total, and one answer at a time with four people in line. Change them at the top of `site/site.py`, then run `sudo systemctl restart chief-site`. Restarting also resets the counts.
- **Think first** is on by default. It is more accurate on hard questions, but an answer can take a minute or two and others wait in line meanwhile. Visitors can turn it off.
- **What it says about you:** it only knows that Fein Industries is an AI and robot development site. To teach it more, edit `SYSTEM` in `site/site.py`. Only add things anyone may read.
- **Privacy:** messages aren't saved or logged on this computer. Cloudflare is able to see the traffic.
- **It can be wrong or say something you wouldn't**, and visitors may try to make it. There is no content filter beyond the model's own.
- Your computer has to be on and awake. The first answer after a quiet spell is slow while the model loads.

## Priorities

1. Get the models running reliably on the graphics card.
2. Chief of staff that picks the model (`chief.py`).
3. Dashboard that shows which model was picked and why (`dashboard.py`).
4. Coding agent in the terminal, where one agent writes code, the tests are run, a second agent looks for bugs, and a third checks that the answer is relevant to the request. Not built yet.
