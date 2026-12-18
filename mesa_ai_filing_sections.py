"""Bounded discovery of exact public EDGAR sections. No execution or AI transport."""
from dataclasses import dataclass
from html.parser import HTMLParser
import re
from urllib.parse import urlparse

FILING_URL=re.compile(r'https://www\.sec\.gov/Archives/edgar/data/([1-9]\d{0,9})/(\d{18})/([a-zA-Z0-9][a-zA-Z0-9_.-]{0,198}\.html?)\Z')
ANCHOR=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{1,140}\Z')
_WS=re.compile(r'\s+')
_BLOCK={'div','p','li','section','h1','h2','h3','h4','h5','td','th'}
_SKIP={'script','style','noscript','svg','head','ix:header','ix:hidden','template','iframe','object'}

@dataclass(frozen=True)
class FilingExcerpt:
    topic:str
    text:str
    url:str

class _FilingHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.chars=0;self.parts=[];self.anchors={};self.links=[];self.current_link=None;self.skip=[]

    def handle_starttag(self,tag,attrs):
        if self.skip or tag in _SKIP:
            if tag in _SKIP:self.skip.append(tag)
            return
        a=dict(attrs)
        if len(self.anchors)>30000 or len(self.links)>5000:raise ValueError('Many filing anchors')
        ident=a.get('id') or a.get('name') if tag=='a' else a.get('id')
        if ident and ANCHOR.fullmatch(ident):self.anchors.setdefault(ident,[]).append(self.chars)
        href=a.get('href','') if tag=='a' else ''
        if href and href.startswith('#') and ANCHOR.fullmatch(href[1:]):
            self.current_link=(href[1:],self.chars,len(self.parts))
        if tag in _BLOCK:self.sep()

    def handle_endtag(self,tag):
        if self.skip:
            if self.skip[-1]==tag:self.skip.pop()
            return
        if tag=='a' and self.current_link:
            target,pos,idx=self.current_link
            label=_WS.sub(' ',' '.join(self.parts[idx:])).strip()
            if 0<len(label)<=100:self.links.append((label,target,pos))
            self.current_link=None
        if tag in _BLOCK:self.sep()

    def handle_data(self,text):
        if self.skip:return
        t=_WS.sub(' ',text)
        if len(t):
            self.parts.append(t);self.chars+=len(t)

    def sep(self):
        if self.parts and self.parts[-1]!='\n':self.parts.append('\n');self.chars+=1


def _label(label):
    low=label.casefold()
    low=re.sub(r'^(?:item\s+)?\d{1,2}[a-z]?\.?\s+','',low)
    return low.replace('–',' ').replace('—',' ').strip(' .:')


def parse_filing_sections(blob:bytes,*,url:str,cik:str,accession:str,form:str)->dict[str,tuple[FilingExcerpt,...]]:
    if type(blob) is not bytes or not 200<=len(blob)<=8_000_000:raise ValueError('Unsupported filing size')
    m=FILING_URL.fullmatch(url)
    if not m or not re.fullmatch(r'\d{1,10}',cik) or int(cik)!=int(m[1]) or m[2]!=accession.replace('-',''):
        raise ValueError('Filing does not match issuer/accession')
    if form not in {'10-K','20-F','40-F'}: return {}
    lookup={'business':{'business','information on the company'},'risk':{'risk factors','key information risk factors'}}
    if form=='10-K': ends={'business':{'risk factors'},'risk':{'unresolved staff comments','cybersecurity','properties','mine safety disclosures'}}
    else: ends={'business':{'operating and financial review and prospects','unresolved staff comments'},'risk':{'information on the company','operating and financial review and prospects'}}
    html=_FilingHTML(); html.feed(blob.decode('utf-8',errors='replace'));html.close()
    text=''.join(html.parts); output={}
    references=[(_label(title),anchor,html.anchors[anchor][0]) for title,anchor,where in html.links
                if anchor in html.anchors and len(html.anchors[anchor])==1 and html.anchors[anchor][0]>where]
    for topic,labels in lookup.items():
        found={(p,a) for label,a,p in references if label in labels}
        if len(found)!=1:continue
        pos,anchor=next(iter(found))
        cuts=[p for label,a,p in references if label in ends[topic] and p>pos]
        if not cuts:continue
        limit=min(cuts)
        if limit-pos<185 or limit-pos>500000:continue
        paragraphs=[]; seen=set()
        for line in text[pos:limit].splitlines():
            q=_WS.sub(' ',line).strip()
            if not 104<=len(q)<=1750 or q in seen or len(q.split())<15:continue
            seen.add(q)
            paragraphs.append(FilingExcerpt(topic,q,url+'#'+anchor))
            if len(paragraphs)>=12: break
        if paragraphs: output[topic]=tuple(paragraphs)
    return output
