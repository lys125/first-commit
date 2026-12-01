import requests
from bs4 import BeautifulSoup
import os
import time  # 新增：加延迟避免反爬
from urllib.parse import urljoin

# 1. 配置基础参数（修改为你的目标网址）
target_url = "https://www.doc88.com/p-39219751972816.html"  # 替换成你的目标网址
save_folder = r"F:\PCB板，电脑网络，电子电路\VS^python\爬虫\doc88_images"  # 仅解决反斜杠问题，仍有中文/特殊字符风险 # 保存图片的文件夹（改名更易识别）
# 增强请求头（适配doc88反爬）
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.doc88.com/",  # 新增：指定来源，避免反爬
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"
}

# 2. 创建保存文件夹
if not os.path.exists(save_folder):
    os.makedirs(save_folder)
print(f"✅ 图片会保存到：{os.path.abspath(save_folder)}")  # 新增：打印完整路径

def crawl_images():
    try:
        # 3. 发送请求获取网页源码（加超时和重试思路）
        response = requests.get(target_url, headers=headers, timeout=15)
        response.raise_for_status()  # 非200状态码抛异常
        response.encoding = response.apparent_encoding  # 自动识别编码

        # 4. 解析HTML提取图片URL
        soup = BeautifulSoup(response.text, "html.parser")
        img_tags = soup.find_all("img")  # 提取所有img标签
        print(f"共找到 {len(img_tags)} 个图片标签")

        # 5. 遍历下载图片
        img_count = 0
        for img in img_tags:
            img_src = img.get("src")  # 获取图片地址
            if not img_src or "placeholder" in img_src:  # 跳过空地址/占位图
                continue
            
            # 处理相对URL为完整地址
            img_full_url = urljoin(target_url, img_src)
            # 过滤非图片地址（比如图标、广告）
            if not img_full_url.endswith(("jpg", "png", "jpeg", "gif")):
                continue

            try:
                # 下载图片（加延迟，避免频繁请求被封）
                time.sleep(1)  # 每下载一张等1秒
                img_response = requests.get(img_full_url, headers=headers, timeout=15)
                img_response.raise_for_status()

                # 保存图片（处理特殊字符，避免命名错误）
                img_suffix = img_full_url.split(".")[-1]
                img_name = f"doc88_img_{img_count}.{img_suffix}"
                img_path = os.path.join(save_folder, img_name)

                # 写入图片文件
                with open(img_path, "wb") as f:
                    f.write(img_response.content)
                
                print(f"✅ 成功下载：{img_full_url} → {img_path}")
                img_count += 1

            except Exception as e:
                print(f"❌ 下载失败：{img_full_url}，错误：{str(e)}")
                continue

        print(f"\n📌 爬取完成！共下载 {img_count} 张图片，保存至 {save_folder} 文件夹")

    except Exception as e:
        print(f"❌ 爬虫整体失败！错误：{str(e)}")

# 执行爬虫
if __name__ == "__main__":
    crawl_images()