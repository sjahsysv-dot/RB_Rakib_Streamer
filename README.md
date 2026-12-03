# RB RAKIB STREAMER

Camera, Screen, ba Screen + Camera diye sorasori Facebook Live e stream korar chhoto desktop tool.
Loop tool theke alada — eta live camera/screen capture kore, video file loop kore na.

## Lagbe
- Windows PC (DirectShow / gdigrab Windows er feature, tai ei tool Windows er jonno)
- EXE build e ffmpeg bundle thake — alada ffmpeg install lagbe na

## Chalano (source theke)
```
python fb_direct_live_streamer.py
```

## EXE banano (Windows)
```
build_exe.bat
```
chalale `dist\RB_Rakib_Streamer.exe` toiri hobe.
GitHub Actions diye banate chaile `build-windows.yml` file ta repo te
`.github/workflows/build-windows.yml` hishebe rakho — tahole Actions theke
**RB_Rakib_Streamer_EXE** artifact download kora jabe.

## Use
1. Facebook e **Live video** > Go Live kholo (profile ba Page theke) — Live Producer khulbe.
2. "Use stream key" select kore **Stream Key** copy koro.
   (Key kauke share korba na. Facebook er key protita live er jonno notun hoy — "persistent stream key" on na thakle live shesh hole key bad hoye jay, porer live e notun key nite hobe.)
3. Tool e stream key boshao.
4. **Refresh Devices** chap dao — camera ar microphone er list dropdown e ashle pochondo moto select koro. Device list na ashle name haate likhe o deya jabe (dropdown editable).
5. Source mode bechhe nao:
   - **Camera** — shudhu webcam/camera diye live
   - **Screen** — shudhu PC screen diye live (FPS default 30)
   - **Screen + Camera** — screen er upore camera chhoto kore bottom-right corner e (320 wide)
6. Quality select koro (1080p / 720p / 480p), tarpor **Start Direct Live** chap dao.
7. Live Producer e preview ashle sekhan theke **Go Live** chaplei public live shuru.
8. Stop korte tool er Stop button chap dao; Facebook eo live end koro.

## Note
- Facebook ekta live sorbochcho 8 ghonta porjonto rakhe — tar beshi cholle FB oi jaygay live kete debe.
- Nijer profile/Page, nijer camera/screen ar nijer content diyei use koro. Onner broadcast / match footage ba copyright content stream korba na.
- Screen capture e ja screen e dekhabe tai live e jabe — private tab, password, personal notification age theke bondho kore nio.
