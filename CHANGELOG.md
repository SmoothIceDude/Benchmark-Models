# Changelog

## 2026-12-26

### Added

- Public chat page for Qwen 3.6 35B-A3B on your own domain, with usage limits and a Think first option. Set it up with site/setup.sh (#10)
- Use the local models over the internet through an OpenAI-style API, protected by tokens you can create and revoke. Set it up with api/setup.sh (#9)

## 2026-12-22

### Added

- Manage models in containers with Portainer, and run Gemma 4 12B in its own container on the graphics card. Set both up with containers/setup.sh. New Kanboard boards also get a Validate column. (#5)
- Chat page at http://localhost:8770 where you can ask the local model questions, reopen past chats, and turn a conversation into a Kanboard task (#7)
- The chat page can read your Kanboard, say whether your projects are organized, and create tasks (#8)
- Qwen 3.6 35B-A3B runs locally with a browser chat page that keeps past chats, plus a chief of staff that picks the model, a dashboard and Kanboard setup (#2)
