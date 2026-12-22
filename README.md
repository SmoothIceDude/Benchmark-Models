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
| RTX 4080 (16 GB) | A larger part of the model runs from system memory, so it is slower |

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
