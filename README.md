# Snapback Adapter Input Viewer

Shows your controller inputs live on your PC, and lets you change the adapter's snapback level.

![Snapback adapter input viewer showing live controller inputs](demo.gif)


## Switch 2 Pro Controller

Based on ~400 recordings of stick releases and fast direction changes.

| | Off | Light | Default | Strong |
|---|---|---|---|---|
| Snapback rate | 100% | 97% | 0% | 0% |
| Initial snapback | 63% | 31% | 1% | 0% |
| Rebound | 44% | 44% | 44% | 0% |
| Average delay | 0 ms | 0 ms | 0.3 ms | 0.3 ms |

## Switch 1 Pro Controller

Based on ~400 recordings of stick releases and fast direction changes. 

Longer delay is due to the Switch 1 Pro controller's slower polling rate.

| | Off | Light | Default | Strong |
|---|---|---|---|---|
| Snapback rate | 47% | 1% | <1% | <1% |
| Initial snapback | 12% | 4% | 4% | 3% |
| Rebound | 0% | 0% | 0% | 0% |
| Average delay | 0 ms | 1.3 ms | 4 ms | 4 ms |

## Requirements
- Windows 10 or 11 (64-bit)
- Snapback adapter hardware

## Installation
1. Download the file ending in `win64.zip` from the [latest release](https://github.com/pheintz/snapback-adapter-input-viewer/releases/latest)
2. Extract it to a folder of your choice
3. Run `SnapbackInputViewer.exe`, and keep it in the same folder as the other files

## Usage
- Pick a snapback filter level at the top of the window
- Right-click the window for skins, colors, size and other settings

## OBS
1. Add a `Browser` source
2. Tick `Local file` and choose `obs.html` from the app's folder
3. Do not transform to resize or the lines might look blurry. Resize the browser source instead.