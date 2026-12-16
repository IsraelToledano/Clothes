# Makes every test photo: drawn pieces (img/prod) and drawn "photos of you wearing it" (img/worn-*.jpg).
# Nothing here is a real photo: the repo is public, so tests never use personal pictures.
import os
from PIL import Image, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); os.makedirs(HERE + "/img/prod", exist_ok=True)
W,H=900,1200
def canvas(): 
    im=Image.new("RGB",(W,H),(246,245,243)); return im, ImageDraw.Draw(im)
def shade(im):
    return im.filter(ImageFilter.GaussianBlur(0.6))
def tee(col, name, collar=True, long=False, buttons=False):
    im,d=canvas(); c=col
    body=[(250,250),(380,200),(520,200),(650,250),(800,420),(700,500),(640,430),(640,1000),(260,1000),(260,430),(200,500),(100,420)]
    if long: body=[(250,250),(380,200),(520,200),(650,250),(760,700),(700,730),(640,460),(640,1000),(260,1000),(260,460),(200,730),(140,700)]
    d.polygon(body, fill=c)
    d.ellipse((390,170,510,250), fill=(246,245,243))
    if collar: d.arc((390,170,510,250),0,180,fill=tuple(max(0,x-25) for x in c),width=10)
    if buttons:
        for y in range(300,960,90): d.ellipse((444,y,456,y+12), fill=(230,230,225))
        d.line((450,250,450,1000), fill=tuple(max(0,x-20) for x in c), width=3)
        d.rectangle((300,340,380,420), outline=tuple(max(0,x-25) for x in c), width=3)
    im=shade(im); im.save(HERE + "/img/prod/"+name+".jpg", quality=88)
def trousers(col, name, cord=False):
    im,d=canvas(); c=col
    d.polygon([(300,160),(600,160),(640,1100),(480,1100),(450,420),(420,1100),(260,1100)], fill=c)
    d.rectangle((300,160,600,215), fill=tuple(max(0,x-15) for x in c))
    if cord:
        for x in range(270,640,9): d.line((x,220,x+(x-450)*0.08,1095), fill=tuple(max(0,v-12) for v in c), width=2)
    im=shade(im); im.save(HERE + "/img/prod/"+name+".jpg", quality=88)
def sneaker(name):
    im,d=canvas()
    d.rounded_rectangle((140,560,780,760), 90, fill=(250,250,250), outline=(215,215,212), width=4)
    d.polygon([(220,560),(430,430),(560,440),(640,560)], fill=(252,252,252), outline=(215,215,212))
    d.polygon([(380,600),(520,520),(600,600),(520,680)], fill=(30,40,80))
    d.rectangle((150,730,770,780), fill=(200,200,205))
    im=shade(im); im.save(HERE + "/img/prod/"+name+".jpg", quality=88)
tee((24,32,58),"navy-shirt",buttons=True,long=True)
tee((200,200,202),"grey-tee")
tee((40,52,86),"navy-tee")
tee((236,233,226),"white-tee")
tee((196,150,152),"pink-tee")
trousers((78,82,52),"olive-cords",cord=True)
trousers((30,38,62),"navy-linen")
trousers((190,178,150),"stone-chinos")
sneaker("nb530")

def worn(top, bottom, name, shoes=(250, 250, 248)):
    im = Image.new("RGB", (900, 1200), (200, 204, 208)); d = ImageDraw.Draw(im)
    d.ellipse((390, 90, 510, 220), fill=(232, 200, 178))
    d.polygon([(330, 250), (570, 250), (640, 600), (580, 610), (560, 420), (560, 640), (340, 640), (340, 420), (320, 610), (260, 600)], fill=top)
    d.polygon([(340, 640), (560, 640), (570, 1080), (470, 1080), (450, 760), (430, 1080), (330, 1080)], fill=bottom)
    d.rectangle((320, 1080, 440, 1120), fill=shoes); d.rectangle((460, 1080, 580, 1120), fill=shoes)
    im.filter(ImageFilter.GaussianBlur(0.6)).save(HERE + "/img/worn-" + name + ".jpg", quality=86)
worn((24, 32, 58), (190, 178, 150), "navy-shirt")
worn((200, 200, 202), (78, 82, 52), "olive-cords")
worn((200, 200, 202), (30, 38, 62), "grey-tee")
worn((196, 150, 152), (190, 178, 150), "pink-tee")
worn((40, 52, 86), (30, 38, 62), "navy-tee")
worn((236, 233, 226), (30, 38, 62), "navy-linen")
