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

## Step 2: Pick a local model

These models can run on an RTX 4090 (24 GB of video memory). The last column shows whether they also fit on a 16 GB card such as the RTX 4080.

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

`qwen3.6:35b` (23 GB) and `flint-1.1` (24 GB) are left out because they leave little or no room for context on a 24 GB card.

To run a model, install [Ollama](https://ollama.com/download):

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Then start one by name:

```bash
ollama run gpt-oss:20b
```

To see how much of it is running on the GPU, run this in another terminal while the model is loaded:

```bash
ollama ps
```
