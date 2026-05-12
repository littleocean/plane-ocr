# Plane OCR

飞机照片注册号自动识别与自动重命名工具。

程序会读取当前目录中的 `jpg`、`jpeg`、`png` 图片，尝试识别飞机机身或机尾上的注册号，读取照片 EXIF 拍摄日期，并自动重命名为：

```text
注册号_日期.jpg
```

例如：

```text
B-1835_2024-02-21.jpg
B-16701_2026-05-11.jpg
JA837A_2025-12-03.jpg
N123AA_2024-08-20.jpg
```

如果 EXIF 中没有拍摄日期，程序会使用文件创建日期。如果没有识别到注册号，程序会打印全部 OCR 原始结果，方便调试。

## 功能

- 自动读取当前目录下的 `jpg/jpeg/png` 图片
- 图像预处理：缩放、灰度化、增强对比度、锐化
- 保存调试图片到 `debug_images/`
- 使用 PaddleOCR 识别英文和数字
- 使用正则表达式筛选飞机注册号
- 从 EXIF 读取拍摄日期
- 自动重命名图片
- 文件重名时自动追加 `_2`、`_3`

## 环境要求

推荐使用：

- Windows 10/11
- Python 3.12 64-bit

本项目在以下组合下测试通过：

```text
Python 3.12.10
paddlepaddle 3.2.2
paddleocr 3.5.0
opencv-python
pillow
numpy 2.3.5
```

## 安装

进入项目目录：

```powershell
cd plane-ocr
```

创建虚拟环境：

```powershell
python -m venv venv
```

激活虚拟环境：

```powershell
.\venv\Scripts\Activate.ps1
```

如果 PowerShell 提示禁止运行脚本，先执行：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

然后重新激活虚拟环境。

安装依赖：

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果 `paddlepaddle` 安装失败，可以单独执行：

```powershell
python -m pip install paddlepaddle==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
```

## 使用

把飞机照片放到 `main.py` 同一个目录，然后运行：

```powershell
python main.py
```

程序会在终端打印 OCR 原始结果，并在识别成功后重命名图片。

## 打包

安装依赖后可以用 PyInstaller 打包：

```powershell
python -m PyInstaller --noconfirm --clean --onedir --name PlaneOCR --console main.py
```

注意：PaddleOCR 打包体积较大，且模型文件需要一起分发。推荐将打包后的整个文件夹复制给其他电脑使用，不要只复制 exe。

## 调试建议

如果识别不到注册号：

- 查看终端输出的 OCR 原始结果
- 查看 `debug_images/` 中的预处理图片
- 尽量使用清晰原图，不要使用压缩严重的图片
- 如果整图干扰太多，可以在 `main.py` 中把 `TAIL_ONLY = False` 改为 `TAIL_ONLY = True`，只识别机尾/后机身区域

## 说明

本项目用于个人飞机照片整理。OCR 对照片角度、清晰度、光线和注册号大小比较敏感，识别结果建议人工抽查。
