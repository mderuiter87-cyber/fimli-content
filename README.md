# fimli-content

Statische inhoud voor de app Fimli, gepubliceerd met GitHub Pages:

- `channels.json`: de witte lijst met kanalen (versie ophogen bij elke wijziging).
- `feed.json`: gecontroleerde filmpjes, elke dag opnieuw gebouwd door de GitHub Action.
- `featured.json`: eigen Fimli-filmpjes voor de grote plek op het kiesscherm (vanaf app 1.1).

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

## Eigen filmpje op de grote plek (`featured.json`, vanaf app 1.1)

Een eigen Fimli-filmpje (zoals "Fimli en de kerstlampjes") krijgt elk kind één keer
op de grote plek van het kiesscherm: de eerste keer dat het kind tussen `bigFrom` en
`bigUntil` een filmpje mag kiezen, ook als het daarna iets anders kiest. Tot en met
`rotateUntil` draait het daarna gewoon mee tussen de andere filmpjes, maar nooit meer
vanzelf groot vooraan. Alleen voor kinderen met een taal uit `languages`.

Per item: `id` (vaste naam, bv. `kerst-2026`; een nieuwe aflevering krijgt een nieuwe
`id` en komt dan weer één keer groot), `youtubeId`, `channelId` (het Fimli-kanaal),
`languages`, `durationSeconds`, `publishedAt`, `bigFrom`, `bigUntil`, `rotateUntil`
(datums `jjjj-mm-dd`). Het filmpje moet openbaar, insluitbaar en "voor kinderen" zijn.

Hoog `version` op bij elke wijziging; de app neemt alleen een hogere versie over dan
de ingebouwde. Weghalen: `"items": []` met een hogere versie.
