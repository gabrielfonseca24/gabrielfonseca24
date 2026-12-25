# Space Noir — Identity guide

## Visual system

| Token | Hex | Usage |
| --- | --- | --- |
| Terminal black | `#0D0D0D` | Primary background |
| Graphite | `#1C1C1C` | Panels and technology badges |
| Steel gray | `#525252` | Borders and dividers |
| Silver | `#A1A1A1` | Secondary text |
| Off-white | `#F5F5F5` | Primary text |

Use JetBrains Mono or Fira Code when designing future graphics. The included SVGs use common monospace font fallbacks for portability.

Use #0D0D0D for the starfield and a subtle #1B1B1B glow behind the portrait. Keep constellation animation in the banner and static stars on data cards.

Visual language: grayscale, generous spacing, monospace labels, simple terminal prompts, and restrained line work. Avoid colorful badges, excessive animations, unverified claims, and decorative clutter.

## Profile details

- Display name: Gabriel Fonseca
- Suggested bio: Cybersecurity student | Aspiring penetration tester | Linux, networking & web security
- Avatar: keep the current GitHub profile picture
- Suggested pinned repository themes: cybersecurity notes, lab journal, secure development, and personal projects. Pin existing repositories only; do not create empty repos just to fill slots.
- README language: English

## Installation (GitHub)

1. Open your GitHub account and check whether a repository named exactly `gabrielfonseca24` already exists.
2. If it does not, create a public repository with that exact name. If it exists, review its current contents and keep a backup before replacing the README.
3. Upload `README.md` and the entire `assets/` folder, preserving the paths and names. This guide does not need to be uploaded.
4. Commit your changes, open your profile, and check that the header and badges appear on both light and dark GitHub themes.
5. Add verified links and earned certifications when available.

For daily updates, include scripts/, tests/ and .github/workflows/profile.yml. The workflow uses the built-in GitHub token and runs on the main branch of gabrielfonseca24/gabrielfonseca24. Without it, the committed SVGs still display and animate.

Official GitHub documentation:
https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme

## Optional updates

The generator uses a short custom description for network-inventory-lab. Update it in scripts/update_profile.py alongside the featured project paragraph in README.md. Use completed certifications only. Keep lab notes limited to authorized training environments; do not include credentials, private targets, or sensitive information.
