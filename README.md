# fimli-content

Statische inhoud voor de app Fimli, gepubliceerd met GitHub Pages:

- `channels.json`: de witte lijst met kanalen (versie ophogen bij elke wijziging).
- `feed.json`: gecontroleerde filmpjes, elke dag opnieuw gebouwd door de GitHub Action.

De app downloadt alleen deze twee bestanden, hooguit één keer per 24 uur, en stuurt
niets mee. De YouTube API-sleutel staat alleen hier als secret `YOUTUBE_API_KEY`,
nooit in de app.

## Eenmalig instellen

1. Maak een **openbare** repository `fimli-content` (GitHub Pages is gratis voor
   openbare repositories).
2. Kopieer uit de app-repository: `assets/content/channels.json`, `tools/build_feed.py`,
   `tools/test_build_feed.py` en de map `tools/fimli-content/.github`.
3. Maak in Google Cloud een project, zet de **YouTube Data API v3** aan en maak een
   API-sleutel die alleen voor die API geldt.
4. Zet de sleutel als secret `YOUTUBE_API_KEY` (Settings > Secrets and variables > Actions).
5. Zet GitHub Pages aan (Settings > Pages > branch `main`, map `/`).
6. Start de Action één keer met de hand (Actions > Feed bijwerken > Run workflow).
7. Controleer `https://<gebruiker>.github.io/fimli-content/feed.json` en zet dat adres,
   als het afwijkt, in `lib/data/remote_content_service.dart` (`baseUrl`).

## Een kanaal of filmpje centraal blokkeren

- Kanaal: zet `"enabled": false` in `channels.json` en hoog `version` op.
- Filmpje: voeg het YouTube-ID toe aan `blockedVideoIds` en hoog `version` op.

Binnen 24 uur volgen alle toestellen.
