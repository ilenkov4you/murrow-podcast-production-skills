# Podster

Tested on real releases of one show, 17-27 November 2026, in Chrome through Claude in Chrome: the form was read on 21 November 2026, a 38.7 MB episode was uploaded and published on 27 November 2026. Podster (https://podster.fm) is a hosting provider for Russian-language podcasters, and its interface is in Russian: field and button names below are as on the site, with English in brackets.

## How it works

The episode is uploaded once to Podster. The show's feed is `https://podster.fm/rss.xml?pid=<podcast id>`; directories the show was submitted to (Apple Podcasts, Spotify, Pocket Casts, Yandex Music and others) read it. Spotify picks up new episodes from this feed; Spotify for Creators only claims the show and cannot upload episodes for it. The podcast id is in the dashboard addresses (`/my/podcasts/<id>/...`). Public show page: `https://<name>.podster.fm`; episode audio: `https://podster.fm/episodes/<guid>/audio.mp3`.

## Before the upload

- **Logging in is the host's job** (in Chrome, where the agent works).
- **New personal data documents block saving.** Podster updates its documents on personal data, and until the account accepts them nothing can be created or changed, including a new episode. The sign: "Сохранить" (Save) gets 405 Method Not Allowed and nothing shows on screen; the page data says "Мы обновили документы о персональных данных. Чтобы создавать и менять материалы, примите их — кнопка вверху страницы" (we have updated the documents; accept them to create and change materials), and the top of the page has a banner with "Ознакомиться и принять" (read and accept). Only the host accepts: the agent stops and asks the host to accept them in Chrome on the computer where the agent works, with the link `https://podster.fm/my/podcasts/<id>/episodes`. In one case, a request that did not name the browser and the computer did not work.
- **The cookie banner covers "Сохранить".** Choose "Только необходимые" (only necessary).

## The form

`https://podster.fm/my/podcasts/<podcast id>/episodes/create` (found from the dashboard; if the address stops working, find the form there and update this file). Fields as read on 21 November 2026; on 16 December 2026 the form was opened again without saving anything, and the fields, the defaults and the buttons were the same:

- **"Аудио" (audio):** up to 500 MB, the form recommends MP3 at 128 kbps, 44,100 Hz, CBR. A hidden `input[type=file]` with `accept` "audio/mpeg, audio/mp4, audio/x-m4a, .mp3, .m4a" - selector `input[type=file][accept*="audio"]` for the parts method in SKILL.md. After the `input` and `change` events the form shows "Загрузка 8 %… 98 %" (uploading) and then the buttons "Заменить" (replace) and "Удалить" (delete). A 38.7 MB file in five parts took about a minute.
- **Cover:** the second hidden `input[type=file]`, `accept` "image/png, image/jpeg"; the form asks for a square from 1400x1400 to 3000x3000. Under 10 MB it goes with `file_upload` straight into the field.
- **"Название" (title):** `input[name=name]`.
- **"Краткое описание" (short description):** `textarea[name=subtitle]`, and there are two: a visible one under the title and a hidden one after the number. Fill in the visible one with `form_input`; the hidden one gets the same text. Read both when checking.
- **"Дата публикации" (publication date):** `input[name=publish_at]`; empty means "Опубликовать сразу (по умолчанию)" (publish at once, the default). Podster shows dates in Moscow time (UTC+3): an episode published at 23:19 in Central Europe showed the next day's date. For a scheduled release, give the time in Moscow time (not checked).
- **"Тип" (type):** `select[name=type]`, "Обычный эпизод" (regular episode) by default. **"Сезон" (season):** `select[name=season]`, "нет" (none) by default.
- **"Номер" (number):** `input[name=number]`. Podster fills it in itself: regular episodes in the show, not counting the trailer, plus one. Compare it with the planned number; if they differ, don't publish - ask the host.
- **"Описание" (description):** a TinyMCE 5 editor whose textarea is hidden. Set the text with a script: `const ed=tinymce.activeEditor;ed.setContent('<p>…</p>…');ed.fire('input');ed.fire('change');ed.save()`, then read it back with `ed.getContent()`; without the events and `save()` the full text may not reach the feed. Every paragraph is its own `<p>`; chapters go as a `<p>` heading and then one `<p>` per "MM:SS Topic"; links as `<a href>`. The hint "до 2000 знаков" (up to 2000 characters) did not hold: 3155 characters of text (4056 with markup) were saved in full.
- **"Дополнительно" (additional):** "Explicit 18+" - radio buttons `explicit`: "Нет" (no, the default), "Да" (yes), "Запикивание" (bleeped). "Приватность эпизода" (episode privacy, collapsed) - leave as it is.

## Publishing

- Buttons: "Сохранить" (save) - with an empty publication date it publishes at once: the request returned 200 "Эпизод успешно создан" (episode created) and the page went to the list of episodes. "Сохранить черновик" (save draft) - a draft. "Отмена" (cancel). There is no "Publish" button.
- "Сохранить" is at the bottom of a long form: `scrollIntoView` from a script did not bring it into view; `computer` with `scroll_to` by its ref did. Press it by ref.
- Before pressing, read every field with a script: title, both short descriptions, `getContent()` of the description, number, type, season, explicit, the name and size of the audio file, the cover file.
- If nothing happens after "Сохранить", read the response to the request (`read_network_requests`): the 405 above shows only there.

## After

- `feed_check.py https://podster.fm/rss.xml?pid=<id> --title "..." --mp3 <file>`: on our releases the size in the feed equaled the uploaded file, so a difference means another file.
- Directories: Spotify and Pocket Casts within 2 h 37 min, Apple Podcasts within about three hours (one release).
- **Yandex Music,** which Russian-speaking listeners use: the episode link is found only in a browser - from outside Russia the Yandex Music API returned 451, and the album page without JavaScript is empty. Open the show's album page `https://music.yandex.ru/album/<album id>` (the mute script first), wait 2-3 seconds and read the links with `[...document.querySelectorAll('a[href*="/album/<album id>/track/"]')].map(x=>[x.href,x.textContent.trim()])`; take the track with the episode title. The page also lists tracks of other albums: take only links of the show's album.
