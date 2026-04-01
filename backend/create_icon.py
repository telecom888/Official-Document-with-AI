import os
import sys

def create_ico_from_png():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Installing Pillow for icon conversion...")
        os.system(f'"{sys.executable}" -m pip install Pillow -q')
        from PIL import Image, ImageDraw, ImageFont
    
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(project_root, 'assets')
    ico_path = os.path.join(assets_dir, 'icon.ico')
    png_path = os.path.join(assets_dir, 'icon.png')
    
    os.makedirs(assets_dir, exist_ok=True)
    
    if os.path.exists(ico_path):
        print(f"ICO icon already exists: {ico_path}")
        return
    
    if os.path.exists(png_path):
        print(f"Creating ICO from PNG: {png_path}")
        img = Image.open(png_path)
        img.save(ico_path, format='ICO', sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
        print(f"Created: {ico_path}")
        return
    
    print("Creating default icon...")
    
    img = Image.new('RGB', (256, 256), color=(196, 30, 58))
    draw = ImageDraw.Draw(img)
    
    try:
        font = ImageFont.truetype("arial.ttf", 120)
    except:
        font = ImageFont.load_default()
    
    draw.text((128, 128), "公", fill='white', font=font, anchor='mm')
    
    img.save(png_path, 'PNG')
    print(f"Created: {png_path}")
    
    img.save(ico_path, format='ICO', sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Created: {ico_path}")

if __name__ == '__main__':
    create_ico_from_png()
