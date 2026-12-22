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
