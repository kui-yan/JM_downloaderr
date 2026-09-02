import jmcomic


def jm_download(JMcomic_ID):
    option = jmcomic.create_option_by_file(r"option.yml")
    JMcomic_ID=input("请输入禁漫ID")
    return jmcomic.download_album(JMcomic_ID, option)

