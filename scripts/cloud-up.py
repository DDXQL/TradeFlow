"""Start Compose with the Cloud Docker client's configured proxy and Java CA."""
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, SubElement, ElementTree

root=Path(__file__).resolve().parents[1]
folder=root/"work/cloud"
folder.mkdir(parents=True,exist_ok=True)
def run(*cmd):
    return subprocess.check_output(cmd,cwd=root,text=True).strip()

# Extract host and port only. Keep credentials and the proxy CA outside image layers.
address=run("docker","run","--rm","eclipse-temurin:21-jre","sh","-c",
            'p=${HTTPS_PROXY#*://}; p=${p##*@}; echo "${p%%/*}"')
if not address:
    subprocess.run(["docker","compose","up","-d","--build"],cwd=root,check=True)
else:
    proxy=urlsplit("//"+address)
    settings=Element("settings")
    node=SubElement(SubElement(settings,"proxies"),"proxy")
    for key,value in {"id":"cloud","active":"true","protocol":"http","host":proxy.hostname,"port":str(proxy.port)}.items():
        SubElement(node,key).text=value
    ElementTree(settings).write(folder/"settings.xml")
    (folder/"compose.yaml").write_text("""services:
  app:
    build:
      secrets: [maven_settings, java_cacerts]
secrets:
  maven_settings:
    file: ./work/cloud/settings.xml
  java_cacerts:
    file: /etc/ssl/certs/java/cacerts
""")
    subprocess.run(["docker","compose","-f","compose.yaml","-f","work/cloud/compose.yaml","up","-d","--build"],cwd=root,check=True)

