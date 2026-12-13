# BudsKit

**Galaxy Buds4 Pro on Windows 11** · [Русский](README.ru.md) · [MIT](LICENSE)

BudsKit is an experimental companion to [BlueCaster](https://github.com/SeiyaFunaokaJP/BlueCaster). Keep the Samsung control channel open, reconnect a saved profile, compare stereo effects, or build offline listening tests from your own music. The app interfaces are in Russian.

| Tool | What it does |
| --- | --- |
| BudsVoice | Keeps the Samsung RFCOMM channel open, shows a volume overlay and requests media pause when Buds disconnect. |
| BudsLink | Connects a saved BlueCaster profile. The status panel can select the built-in Dynamic EQ preset. |
| BudsStage | Adjusts stereo width, early reflections and bass. Compare processed and dry audio with A and B. Both paths share a peak limiter. |
| BudsLab | Generates six local listening and analysis pages, including ABX, a triangle test and a spectrum view. |

## Tested setup

The development setup used Windows 11 x64, BlueCaster 3.1.4, Galaxy Buds4 Pro and a Realtek 0BDA:A728 adapter already using WinUSB. BlueCaster reported SSC at 24-bit / 96 kHz and 584 kbps on that setup. Other configurations may negotiate different formats. Reconnection sometimes times out. The portable source has not been tested on other PCs.

This independent project does not include BlueCaster, drivers, firmware, third-party artwork or music. It is not affiliated with Samsung or BlueCaster.

## Connect your earbuds

1. Confirm playback in BlueCaster first. Name the saved profile **Galaxy Buds4 Pro | SSC**. Keep BlueCaster running.
2. Enable English (United States) voice commands in the Galaxy Buds app. The earbuds handle recognition. The helper does not record your voice.
3. Install Python 3.12 or newer with Tk. From the project root, run these commands in PowerShell. Use your own Bluetooth address with colon separators.

~~~powershell
$env:BUDS_ADDRESS = Read-Host "Buds Bluetooth address"
pythonw -I voice/ConnectBuds.pyw
pythonw -I voice/Panel.pyw
~~~

Try “Stop music” and “Play music” while wearing both buds. Allow one helper instance per Windows user. The helper keeps running after the panel closes. To stop it, use the same PowerShell window.

~~~powershell
pythonw -I voice/BudsVoice.pyw --stop
~~~

No startup entry is installed. Extra connection attempts require BlueCaster auto-reconnect and the tested Realtek adapter. Connecting may affect an existing phone connection.

**Auto-pause** uses Windows PowerShell and Windows media sessions. The helper requests pause on all playing sessions that support it when BlueCaster reports the earbuds have disconnected themselves. Closing the case and some other remote disconnects can produce the same event. Reconnecting does not send a play command.

## Optional system audio processing

BudsStage uses Windows process loopback to capture application audio, excluding its own process tree. It renders a second copy to the chosen physical output and routes that copy to the earbuds through a temporary BlueCaster profile.

**Silence the external speakers on the device itself before starting.** Otherwise the original and processed copies can both be audible there. Start at low headphone volume. Use a stereo 96 kHz default output and .NET 10 SDK x64. Keep the same PowerShell session with BUDS_ADDRESS set.

~~~powershell
dotnet build audio -c Release
dotnet run --project dsptest -c Release
Get-PnpDevice -Class AudioEndpoint -PresentOnly | Where-Object InstanceId -like 'SWD\MMDEVAPI\{0.0.0.*' | Select-Object FriendlyName, InstanceId | Format-List
$env:BUDS_OUTPUT_ID = (Read-Host "Paste the default output InstanceId") -replace '^SWD\\MMDEVAPI\\',''
& .\audio\bin\Release\net10.0-windows\BudsStage.exe
~~~

The app checks the output ID and tries to restore the previous SSC profile on exit. If recovery fails, reselect the original profile manually. Keep the Rollback directory and local logs private.

## Optional offline tests

Install FFmpeg with libmp3lame on PATH. Use three local stereo 16-bit, 44.1 kHz FLAC files at least 93 seconds long. Choose recordings without long silent passages.

~~~powershell
python -m pip install numpy
python lab/generate.py first.flac second.flac third.flac
~~~

Open the pages in local-tests. ABX uses seconds 60–92 of the first file. The triangle test and spectrum view use all three files. The Bluetooth codec stays the same during a comparison. The pages contain audio or derived data, so keep them private.

## Reporting problems

Include the Windows build, BlueCaster version, adapter model and steps to reproduce. Remove Bluetooth addresses, local paths and pairing data before sharing diagnostics. Do not upload your settings, HCI captures, generated music pages or credentials.
