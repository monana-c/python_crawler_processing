from urllib.parse import unquote

encoded_string = "main_url%22%3 A%22 https%3 A%2 F%2 Fv26-web.toutiaovod.com%2 Fc73603bb5ccaf51e9b5eda2289c76b85%2 F67d2e25c%2 Fvideo%2 Ftos%2 Fcn%2 Ftos-cn-ve-0026%2 FoIpRETh0mAURHOBlAlQiLySUIfIJz7iAyQAxSA%2 F%3 Fa%3 D24%26 ch%3 D0%26 cr%3 D0%26 dr%3 D0%26 er%3 D0%26 lr%3 Dunwatermarked%26n et%3 D5%26 cd%3 D0%257 C0%257 C0%257 C0%26 cv%3 D1%26 br%3 D1559%26 bt%3 D1559%26 cs%3 D0%26 ds%3 D3%26 eid%3 D21760%26 ft%3 D1-MljQvnppftozLdCsd.C_bAja-CInCTmGdc6B0drSfZtYpHDDVYFAPWb0 .6 uusZ.%26 mime_type%3 Dvideo_mp4%26 qs%3 D0%26 rc%3 DOzNmaWY6ZjM4PDs4NmU0N0BpamU5dms5cnc1eDMzNGQzM0AyXzItYTQyNmExYjRgL18zYSM2XmUwMmRzLTZgLS1kLi9zcw%253 D%253 D%26 btag%3 Dc0000e00028000%26 dy_q%3 D1741869959%26 feature_id%3 D1229c61d4e863560fb994c11be849377%26 l%3 D20250313204559677483850584CCCE998F%22%2"
encoded_string = encoded_string.strip()
decoded_string = unquote(encoded_string.replace(' ',''))
print(decoded_string)  # 输出: Hello World! This is a test.