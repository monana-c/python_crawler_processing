@echo off
chcp 65001 >nul

echo 开始下载视频...
yt-dlp ^
  -a "C:\Users\DELL\Desktop\dongaohuihuifang.txt" ^
  -f bestvideo+bestaudio ^
  --external-downloader aria2c ^
  --external-downloader-args "aria2c:-x 16 -k 1M" ^
  -o "E:\音效原始数据未处理\BEIJING-2022-REPLAYS-HIGHLIGHTS\%(title)s.%(ext)s"


echo 全部下载完成！
pause
