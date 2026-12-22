# Troubleshooting

## macOS says the file cannot be opened
macOS blocks scripts that were downloaded and are not signed by a paid Apple developer. Either:
- open **System Settings, Privacy & Security**, scroll down and press **Open Anyway**, or
- open Terminal, type `bash ` with a space, drag the file into the window and press Return.

## Windows shows "Windows protected your PC"
Press **More info**, then **Run anyway**. To avoid it, right-click the ZIP before unzipping, choose **Properties** and tick **Unblock**.

## The installer stops
Run it again; it continues where it stopped.
- *Not enough space*: 8 GB must be free.
- *Wrong checksum*: the download was damaged or replaced. Try another network. Do not skip this check.
- *Path too long* (Windows): move the folder to `C:\Animora`.
- *Hash mismatch*: a package changed at its source. Please report it; do not remove the checksums.

## "Rosetta" on a Mac
Rhubarb, used only for lip sync of your own recordings, is made for Intel Macs. To use it, run this once in Terminal:

```bash
softwareupdate --install-rosetta
```

Without it, recordings use a simpler method that follows loudness.

## The page does not open
Look at the window that Start opened. If it says that the address is in use, press **Stop**, then **Start**. To use another address, set `ANIMORA_PORT=8421` in the file `.env`.

## "Only … GB of memory is free"
Close the browser tabs and apps you do not need. The studio does not start a render that would make the computer swap.

## 3D is very slow
Open **This computer**. If Blender says that it renders on the processor, no graphics chip was found. Choose *Fast, simpler light*, 720p, or 2D Cartoon.

## A film finished with problems
Open **Report**. It names the shot and the reason, and can render only that shot again.

## My 3D model stands still, floats or faces the wrong way
Open its **Bones** list and check that hips, head, arms and legs point to the right bones. Use **Turn** if it looks sideways and **Size** if it is too small. Pink parts mean that the pictures are not inside the file: pack them and upload it again. A model without a skeleton cannot walk.

## My drawing comes apart at the joints
Let the parts overlap more: the joint is placed in the middle of the overlap. All layers need the same canvas size.

## A line sounds wrong
Spell out numbers and short forms ("twenty", not "20"). Try another tempo, or record the line yourself.

## 3D films stop or stay on the first picture
The first 3D film on a Mac prepares the graphics chip, which can take several minutes, once. If the chip fails or stays silent for ten minutes, the studio continues on the processor by itself and says so in the quality report. To use the processor from the start, put `ANIMORA_BLENDER_DEVICE=cpu` in the `.env` file.

## Kannada lines have no voice
Run the installer once more: the Kannada voices are a separate download of about 90 MB. The voices read Kannada letters only, so write numbers and English words in Kannada letters.

## Start again from nothing
Close the studio and rename the `data` folder. A new one is made at the next start.

## Logs
`data/animora.log`, and the log of each film on the **Queue** page.
