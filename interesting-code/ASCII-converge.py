from PIL import Image
chars = " .,-:;+*#%@"
def img2ascii(path, w=80):
    img = Image.open(path).convert("L")
    r = w / img.width
    img = img.resize((w, int(img.height*r*0.5)))
    out=""
    for y in range(img.height):
        for x in range(img.width):
            g = img.getpixel((x,y))
            out += chars[int(g/255*(len(chars)-1))]
        out+="\n"
    print(out)
img2ascii("test.jpg")
