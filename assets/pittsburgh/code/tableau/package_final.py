from pathlib import Path
import xml.etree.ElementTree as E
import zipfile
root=Path(__file__).resolve().parent
p=root/'Pittsburgh_Air_Quality_Midterm.twb'
t=E.parse(p);r=t.getroot();zones=r.find('./dashboards/dashboard/zones')
for z in zones:
    if z.get('id')=='8':
        z.attrib={'h':'7000','id':'8','type-v2':'text','w':'100000','x':'0','y':'11000'}
        for child in list(z):z.remove(child)
        text=E.SubElement(z,'formatted-text')
        for name,color in [('Avalon','#4e79a7'),('Clairton','#f28e2b'),('Lawrenceville','#e15759'),('Liberty','#76b7b2'),('North Braddock','#59a14f'),('Parkway East Near-Road','#edc948')]:
            E.SubElement(text,'run',{'fontname':'Arial','fontsize':'13','fontcolor':color}).text='■ '
            E.SubElement(text,'run',{'fontname':'Arial','fontsize':'11','fontcolor':'#333333'}).text=name+'     '
        st=E.SubElement(z,'zone-style');E.SubElement(st,'format',{'attr':'border-style','value':'none'});E.SubElement(st,'format',{'attr':'margin','value':'8'})
# Keep the dashboard as the opening view.
for win in r.findall('./windows/window'):
    if win.get('class')=='dashboard':
        win.set('maximized','true')
E.indent(r);t.write(p,encoding='utf-8',xml_declaration=True)
packaged=E.fromstring(E.tostring(r))
for con in packaged.findall('.//named-connection/connection'):
    con.set('directory','Data')
with zipfile.ZipFile(root/'Pittsburgh_Air_Quality_Midterm.twbx','w',zipfile.ZIP_DEFLATED) as z:
    z.writestr(p.name,E.tostring(packaged,encoding='utf-8',xml_declaration=True))
    z.write(root/'data/tableau_daily.csv','Data/tableau_daily.csv')
print(root/'Pittsburgh_Air_Quality_Midterm.twbx')
