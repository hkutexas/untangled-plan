"""Generates the four draw.io diagrams. Final = MVP + components flagged final=True (same ids/names).
Run: python diagrams/generate.py  -> writes diagrams/*.drawio and checks for overlapping leaf cells."""
import os
from xml.sax.saxutils import escape

OUT = os.path.dirname(os.path.abspath(__file__))
RED = "#C00000"
CAT = dict(compute="#ED7100", db="#C925D1", net="#8C4FFF", storage="#7AA116", sec="#DD344C",
           mgmt="#E7157B", integ="#E7157B", analytics="#8C4FFF")
GROUP = dict(
    cloud="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_aws_cloud_alt;strokeColor=#232F3E;fontColor=#232F3E;dashed=0;",
    region="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_region;strokeColor=#00A4A6;fontColor=#147EBA;dashed=1;",
    account="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_account;strokeColor=#CD2264;fontColor=#CD2264;dashed=0;",
    vpc="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_vpc2;strokeColor=#8C4FFF;fontColor=#8C4FFF;dashed=0;",
    pub="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_public_subnet;strokeColor=#7AA116;fillColor=#F2F6E8;fontColor=#248814;dashed=0;",
    priv="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_private_subnet;strokeColor=#00A4A6;fillColor=#E6F6F7;fontColor=#147EBA;dashed=0;",
    dc="shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_corporate_data_center;strokeColor=#7D8998;fontColor=#5A6C86;dashed=0;",
    az="strokeColor=#147EBA;fontColor=#147EBA;dashed=1;",
    plain="strokeColor=#666666;fontColor=#333333;dashed=0;rounded=1;",
)
GROUP_BASE = ("points=[];outlineConnect=0;gradientColor=none;html=1;whiteSpace=wrap;fontSize=13;fontStyle=1;container=1;"
              "pointerEvents=0;collapsible=0;recursiveResize=0;verticalAlign=top;align=left;spacingLeft=30;")


class Diagram:
    def __init__(self, name, title, final):
        self.name, self.title, self.final = name, title, final
        self.cells, self.pos, self.leaves, self.ids = [], {"1": (0, 0)}, [], set()

    def _add(self, cid, value, style, x, y, w, h, parent="1", leaf=True):
        assert cid not in self.ids, cid
        self.ids.add(cid)
        px, py = self.pos[parent]
        self.pos[cid] = (x, y)
        self.cells.append(f'<mxCell id="{cid}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" vertex="1" parent="{parent}">'
                          f'<mxGeometry x="{x - px}" y="{y - py}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        if leaf:
            self.leaves.append((cid, x, y, w, h))

    def show(self, final):
        return self.final or not final

    def group(self, cid, label, kind, x, y, w, h, parent="1", final=False, fill="none"):
        if not self.show(final):
            return
        style = GROUP_BASE + GROUP[kind] + ("" if "fillColor" in GROUP[kind] else f"fillColor={fill};")
        if final:
            style = style.replace("strokeColor=", f"strokeColor={RED};x=").replace(";x=#", ";oldStroke=#") + "dashed=1;strokeWidth=2;"
            label += "  [FINAL]"
        self._add(cid, label, style, x, y, w, h, parent, leaf=False)

    def label(self, cid, text, x, y, w=136, h=44, parent="1", final=False, size=10, bold=False, align="center"):
        color = RED if final else "#232F3E"
        style = (f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=top;fontSize={size};fontColor={color};"
                 f"fontStyle={1 if bold else 0};strokeColor=none;fillColor=none;")
        self._add(cid, text, style, x, y, w, h, parent)

    def badge(self, cid, x, y, parent):
        self._add(cid + "_badge", "FINAL", f"rounded=1;html=1;fillColor={RED};fontColor=#FFFFFF;strokeColor=none;fontSize=8;fontStyle=1;",
                  x, y, 34, 14, parent, leaf=False)

    def icon(self, cid, text, x, y, res=None, shape=None, cat="compute", parent="1", final=False, size=48, lpos="bottom", lw=136):
        """AWS icon at (x,y) with a separate wrapped text label underneath (136 px wide, centred)."""
        if not self.show(final):
            return
        fill = CAT.get(cat, cat)
        if res:
            style = (f"sketch=0;outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor={fill};strokeColor=#ffffff;dashed=0;"
                     f"verticalLabelPosition=bottom;verticalAlign=top;align=center;html=1;fontSize=10;aspect=fixed;"
                     f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{res};")
        else:
            style = (f"sketch=0;outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor={fill};strokeColor=none;dashed=0;"
                     f"verticalLabelPosition=bottom;verticalAlign=top;align=center;html=1;fontSize=10;aspect=fixed;pointerEvents=1;"
                     f"shape=mxgraph.aws4.{shape};")
        self._add(cid, "", style, x, y, size, size, parent)
        if lpos == "right":
            self.label(cid + "_lbl", text + (" [Final]" if final else ""), x + size + 4, y, w=lw, h=size, parent=parent, final=final, align="left")
        else:
            self.label(cid + "_lbl", text + (" [Final]" if final else ""), x + size / 2 - lw / 2, y + size + 2, w=lw, parent=parent, final=final)
        if final:
            self.badge(cid, x + size - 8, y - 8, parent)

    def box(self, cid, text, x, y, w, h, parent="1", final=False, fill="#DAE8FC", stroke="#6C8EBF", size=11, align="left"):
        if not self.show(final):
            return
        style = (f"rounded=1;whiteSpace=wrap;html=1;fillColor={'#FFF2CC' if final else fill};"
                 f"strokeColor={RED if final else stroke};fontSize={size};align={align};verticalAlign=top;spacing=6;"
                 + ("dashed=1;strokeWidth=2;" if final else ""))
        self._add(cid, text, style, x, y, w, h, parent)
        if final:
            self.badge(cid, x + w - 40, y - 7, parent)

    def edge(self, src, dst, text="", dashed=False, final=False, exit=None, entry=None, pts=None, lx=0):
        if not self.show(final) or src not in self.ids or dst not in self.ids:
            return
        style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;fontSize=9;labelBackgroundColor=#FFFFFF;"
                 f"strokeColor={RED if final else '#232F3E'};fontColor={RED if final else '#232F3E'};"
                 + ("dashed=1;" if dashed else "") + (f"exitX={exit[0]};exitY={exit[1]};" if exit else "")
                 + (f"entryX={entry[0]};entryY={entry[1]};" if entry else "")
                 + ("exitPerimeter=0;entryPerimeter=0;" if pts else ""))
        eid = f"e_{src}_{dst}"
        geo = ('<Array as="points">' + "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in pts) + '</Array>') if pts else ""
        self.cells.append(f'<mxCell id="{eid}" value="{escape(text)}" style="{style}" edge="1" parent="1" source="{src}" target="{dst}">'
                          f'<mxGeometry x="{lx}" relative="1" as="geometry">{geo}</mxGeometry></mxCell>')

    def check_overlaps(self):
        bad = []
        for i, (a, ax, ay, aw, ah) in enumerate(self.leaves):
            for b, bx, by, bw, bh in self.leaves[i + 1:]:
                if ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                    bad.append((a, b))
        return bad

    def write(self, w, h):
        body = "".join(self.cells)
        xml = (f'<mxfile host="app.diagrams.net"><diagram id="{self.name}" name="{escape(self.title)}">'
               f'<mxGraphModel dx="{w}" dy="{h}" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
               f'pageScale="1" pageWidth="{w}" pageHeight="{h}" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
               f"{body}</root></mxGraphModel></diagram></mxfile>")
        with open(os.path.join(OUT, self.name + ".drawio"), "w", encoding="utf-8") as f:
            f.write(xml)
        return len(self.cells)


def legend(d, x, y, infra=True):
    d.box("legend", "<b>Legend</b><br>"
          "&#9632; Solid arrow: request / data flow<br>"
          "&#9632; Dashed arrow: replication or async flow<br>"
          + ("&#9632; Icons: official AWS Architecture Icons (draw.io <i>aws4</i> library)<br>" if infra else
             "&#9632; Blue boxes: application modules; AWS icons: AWS services<br>")
          + "&#9632; <font color='#C00000'><b>Red / dashed / FINAL badge</b></font>: final-product only<br>"
          "&#9632; Names identical in MVP and final diagrams<br>"
          "&#9632; No Kafka, RabbitMQ, OpenSearch; Redis final only",
          x, y, 300, 150, fill="#FFFFFF", stroke="#999999", size=10)


# ----------------------------------------------------------------------------------------------- infrastructure
def infra(final):
    d = Diagram("infra-final" if final else "infra-mvp",
                "AWS infrastructure - " + ("Final product (ca-central-1 + DR ca-west-1)" if final else "MVP (ca-central-1)"), final)
    d.label("title", ("Helix replacement - AWS infrastructure, FINAL product (ECS on Fargate; EKS variant shown as dashed alternative)" if final else
                      "Helix replacement - AWS infrastructure, MVP (ECS on Fargate; EKS variant shown as dashed alternative)"),
            20, 10, 1600, 30, size=18, bold=True, align="left")

    # outside AWS
    d.icon("users", "Users: 2,000 concurrent / 10,000 named (internet, browser)", 130, 140, shape="users", cat="#232F3E")
    d.icon("idp", "Corporate IdP (SAML/OIDC) - SSO", 130, 280, shape="traditional_server", cat="#7D8998")
    d.icon("saas", "SaaS / webhook event sources", 130, 420, shape="traditional_server", cat="#7D8998")
    d.group("dc", "Corporate data center (on-prem)", "dc", 20, 560, 300, 620)
    d.icon("cgw", "Customer gateway (on-prem router)", 60, 610, shape="customer_gateway", cat="net", parent="dc", lpos="right", lw=110)
    d.icon("collector", "Event collectors (disk spool, retry on 429/503)", 60, 740, shape="traditional_server", cat="#7D8998", parent="dc")
    d.icon("monitoring", "On-prem monitoring (PATROL, SNMP, syslog)", 200, 740, shape="traditional_server", cat="#7D8998", parent="dc")
    d.icon("helix", "BMC Helix (legacy): exports, Discovery feed (pulled by cmdb-sync)", 60, 870, shape="traditional_server", cat="#7D8998", parent="dc")
    d.icon("vcenter", "vCenter / SCCM APIs (pulled by cmdb-sync)", 200, 870, shape="traditional_server", cat="#7D8998", parent="dc")
    d.icon("scanners", "Discovery scanners (on-prem VMs, Infra Ops), via DX/VPN", 60, 1000, shape="traditional_server", cat="#7D8998", parent="dc", final=True)
    d.icon("dxrouter", "DX router @ Equinix TR2", 200, 1000, shape="customer_gateway", cat="net", parent="dc", final=True)
    legend(d, 20, 1220)

    cloud_w = 2700 if final else 1380
    d.group("cloud", "AWS Cloud", "cloud", 340, 50, cloud_w, 1840)
    d.icon("r53", "Route 53 public zone" + (" + private zone, failover health checks" if final else ""), 600, 90, res="route_53", cat="net", parent="cloud", lpos="right", lw=150)
    d.icon("acm", "ACM certificates (on ALBs)", 900, 90, res="certificate_manager_3", cat="sec", parent="cloud", lpos="right", lw=120)

    # primary region
    region_w = 1860 if final else 1340
    d.group("region", "Region ca-central-1 (prod account)", "region", 360, 200, region_w, 1340, parent="cloud")
    d.icon("waf", "AWS WAF web ACL (managed rules + rate-based)", 410, 250, res="waf", cat="sec", parent="region", lpos="right", lw=150)
    d.icon("vpn", "Site-to-Site VPN, 2 tunnels" + (" (backup to DX)" if final else ""), 380, 560, res="site_to_site_vpn", cat="net", parent="region", lw=120)
    d.icon("dx", "Direct Connect 1 Gbps + DX gateway (prod, non-prod, DR VGWs)", 380, 760, res="direct_connect", cat="net", parent="region", final=True, lw=120)

    vpc_w = 1660 if final else 1140
    d.group("vpc", "Prod VPC 10.40.0.0/16", "vpc", 520, 330, vpc_w, 950, parent="region")
    d.icon("s3gw", "S3 gateway endpoint (no NAT for S3)", 800, 345, shape="endpoints", cat="net", parent="vpc", lpos="right", lw=130)
    d.icon("igw", "Internet gateway", 1060, 345, shape="internet_gateway", cat="net", parent="vpc", lpos="right", lw=90)
    d.icon("vgw", "Virtual private gateway", 540, 700, shape="vpn_gateway", cat="net", parent="vpc", lw=90)

    azs = [("a", "ca-central-1a", 640, False), ("b", "ca-central-1b", 1160, False), ("d", "ca-central-1d", 1680, True)]
    cidr = {"a": (0, 16, 64), "b": (1, 32, 65), "d": (2, 48, 66)}
    for z, name, x, zf in azs:
        if not d.show(zf):
            continue
        g = f"az{z}"
        d.group(g, f"Availability Zone {name}", "az", x, 420, 500, 840, parent="vpc", final=zf)
        d.group(f"pub{z}", f"Public subnet 10.40.{cidr[z][0]}.0/24", "pub", x + 10, 450, 480, 150, parent=g, final=zf)
        d.icon(f"nat{z}", "NAT gateway", x + 420, 490, shape="nat_gateway", cat="net", parent=f"pub{z}", final=zf, lw=100)
        d.group(f"app{z}", f"Private app subnet 10.40.{cidr[z][1]}.0/20", "priv", x + 10, 615, 480, 440, parent=g, final=zf)
        d.group(f"data{z}", f"Private data subnet 10.40.{cidr[z][2]}.0/24", "priv", x + 10, 1070, 480, 180, parent=g, final=zf)

    d.icon("alb_pub", "ALB public (nodes in every AZ)", 700, 490, shape="application_load_balancer", cat="net", parent="puba", lw=120)
    d.icon("alb_int", "ALB internal (on-prem ingest" + (", discovery)" if final else ")"), 900, 490, shape="application_load_balancer", cat="net", parent="puba", lw=120)
    d.label("pubnote", "ALB and NAT nodes per AZ; public ALB only reachable through WAF", 1220, 490, w=200, parent="pubb")

    svc_mvp = [("web", "web-api (UI, REST, SSE) x2, 1 vCPU/2 GB"), ("ingest", "ingest-api x1, 0.5 vCPU/1 GB"),
               ("proc", "event-processor x1, 1 vCPU/2 GB"), ("disp", "dispatcher x1, 0.5 vCPU/1 GB (SES, webhooks)"),
               ("cmdb", "cmdb-sync x1, 0.5 vCPU/1 GB (AWS Config, vCenter, Helix)")]
    svc_fin = [("recon", "discovery-recon, 1 vCPU/2 GB"), ("wf", "workflow-engine, 1 vCPU/2 GB"),
               ("rpt", "reporting-svc, 1 vCPU/4 GB"), ("arch", "archiver (scheduled task)"),
               ("mig", "migration-runner (time-boxed), 4 vCPU/8 GB")]
    for z, _, x, zf in azs:
        if not d.show(zf):
            continue
        items = [s for s in svc_mvp if not (z != "a" and s[0] == "cmdb")]
        for i, (sid, txt) in enumerate(items):
            d.icon(f"{sid}_{z}", "Fargate task: " + txt, x + 60 + (i % 3) * 150, 660 + (i // 3) * 100, res="fargate", cat="compute", parent=f"app{z}", final=zf)
        fin = [s for s in svc_fin if not (z != "a" and s[0] in ("arch", "mig"))]
        for i, (sid, txt) in enumerate(fin):
            d.icon(f"{sid}_{z}", "Fargate task: " + txt, x + 60 + (i % 3) * 150, 860 + (i // 3) * 100, res="fargate", cat="compute", parent=f"app{z}", final=True)
    d.box("eksvar", "<b>EKS variant (cost column 'EKS')</b>: same subnets; EKS control plane + managed node group "
          + ("9-10" if final else "4-5") + " x m7g.xlarge (Graviton, gp3 50 GB)", 1180, 965, 300, 70, parent="appb",
          fill="#FFFFFF", stroke="#ED7100", size=9)

    d.icon("rds", "RDS PostgreSQL 17 " + ("db.r6g.2xlarge" if final else "db.r6g.xlarge") + " Multi-AZ primary, gp3 " + ("800" if final else "400") + " GB",
           700, 1110, res="rds", cat="db", parent="dataa", lpos="right", lw=140)
    d.icon("redis_a", "ElastiCache Redis OSS cache.m7g.large primary", 970, 1110, res="elasticache", cat="db", parent="dataa", final=True, lpos="right", lw=108)
    d.icon("rds_sb", "RDS Multi-AZ standby (synchronous)", 1220, 1110, res="rds", cat="db", parent="datab", lpos="right", lw=140)
    d.icon("redis_b", "ElastiCache Redis replica (auto-failover)", 1490, 1110, res="elasticache", cat="db", parent="datab", final=True, lpos="right", lw=110)
    d.icon("rds_rr", "RDS read replica db.r6g.xlarge (async, reporting)", 1740, 1110, res="rds", cat="db", parent="datad", final=True, lpos="right", lw=150)

    regional = [("ecs", "Amazon ECS (cluster helix-prod, Fargate ARM64)", "ecs", "compute", False),
                ("eks", "Amazon EKS (variant only, $73/mo control plane)", "eks", "compute", False),
                ("ecr", "Amazon ECR (images)", "ecr", "compute", False),
                ("s3", "Amazon S3 (attachments, logs" + (", event archive; CRR to DR)" if final else ")"), "s3", "storage", False),
                ("sm", "Secrets Manager", "secrets_manager", "sec", False), ("kms", "AWS KMS (CMKs)", "key_management_service", "sec", False),
                ("cw", "CloudWatch (logs, metrics, alarms, Container Insights)", "cloudwatch_2", "mgmt", False),
                ("ct", "CloudTrail (org trail)", "cloudtrail", "mgmt", False),
                ("gd", "GuardDuty", "guardduty", "sec", False), ("ses", "Amazon SES (email from dispatcher)", "simple_email_service", "sec", False),
                ("eb", "EventBridge (AWS alarms -> public ALB /ingest)", "eventbridge", "integ", False),
                ("cfg", "AWS Config aggregator (existing; read by cmdb-sync)", "config", "mgmt", False),
                ("athena", "Athena (archived events)", "athena", "analytics", True), ("glue", "Glue Data Catalog", "glue", "analytics", True)]
    for i, (cid, txt, res, cat, fin) in enumerate(regional):
        d.icon(cid, txt, 560 + (i % 8) * 150, 1310 + (i // 8) * 105, res=res, cat=cat, parent="region", final=fin)

    # non-prod account
    d.group("np", "Non-prod account (dev + staging), ca-central-1, same topology: 2 AZ, 1 NAT", "account", 360, 1560, 1340, 310, parent="cloud")
    np_items = [("np_alb", "ALB public + ALB internal", None, "application_load_balancer", "net", False),
                ("np_nat", "NAT gateway x1", None, "nat_gateway", "net", False),
                ("np_ecs", "ECS Fargate: staging 24x7, dev 264 h/mo", "fargate", None, "compute", False),
                ("np_rds_stg", "RDS staging " + ("db.r6g.xlarge" if final else "db.r6g.large") + " Single-AZ", "rds", None, "db", False),
                ("np_rds_dev", "RDS dev " + ("db.t4g.large" if final else "db.t4g.medium") + " Single-AZ", "rds", None, "db", False),
                ("np_vpn", "Site-to-Site VPN (non-prod)" + ("; VGW on DX gateway" if final else ""), "site_to_site_vpn", None, "net", False),
                ("np_waf", "WAF web ACL", "waf", None, "sec", False),
                ("np_sec", "Secrets Manager + KMS", "secrets_manager", None, "sec", False),
                ("np_cw", "CloudWatch + GuardDuty", "cloudwatch_2", None, "mgmt", False),
                ("np_r53", "Route 53 zone", "route_53", None, "net", False),
                ("np_eks", "EKS non-prod cluster (variant only)", "eks", None, "compute", False),
                ("np_s3", "S3 + SES sandbox + EventBridge", "s3", None, "storage", False),
                ("np_redis", "ElastiCache Redis cache.t4g.medium x1", "elasticache", None, "db", True)]
    for i, (cid, txt, res, shape, cat, fin) in enumerate(np_items):
        d.icon(cid, txt, 400 + (i % 8) * 160, 1610 + (i // 8) * 120, res=res, shape=shape, cat=cat, parent="np", final=fin)

    # DR region
    if final:
        d.group("dr", "DR region ca-west-1 (pilot light)", "region", 2260, 200, 760, 1340, parent="cloud", final=True)
        d.group("drvpc", "DR VPC 10.41.0.0/16", "vpc", 2280, 330, 720, 760, parent="dr", final=True)
        d.group("drpub", "Public subnets (2 AZ)", "pub", 2300, 380, 680, 150, parent="drvpc", final=True)
        d.icon("dr_alb", "ALB public + internal (idle, pre-created)", 2340, 420, shape="application_load_balancer", cat="net", parent="drpub", final=True)
        d.icon("dr_nat", "NAT gateway x1", 2540, 420, shape="nat_gateway", cat="net", parent="drpub", final=True)
        d.icon("dr_vgw", "Virtual private gateway (DX GW association)", 2740, 420, shape="vpn_gateway", cat="net", parent="drpub", final=True)
        d.group("drapp", "Private app subnets (2 AZ)", "priv", 2300, 550, 680, 220, parent="drvpc", final=True)
        d.icon("dr_ecs", "ECS services, desired count 0 (scale on failover)", 2340, 590, res="fargate", cat="compute", parent="drapp", final=True)
        d.icon("dr_eks", "EKS variant: warm cluster + 2 x m7g.large", 2540, 590, res="eks", cat="compute", parent="drapp", final=True)
        d.group("drdata", "Private data subnets", "priv", 2300, 790, 680, 280, parent="drvpc", final=True)
        d.icon("dr_rds", "RDS cross-region read replica db.r6g.xlarge (promote on DR)", 2340, 830, res="rds", cat="db", parent="drdata", final=True)
        d.icon("dr_bkp", "Replicated automated backups (PITR)", 2540, 830, res="rds", cat="db", parent="drdata", final=True)
        dr_reg = [("dr_s3", "S3 replica (CRR from prod)", "s3", "storage"), ("dr_ecr", "ECR replica", "ecr", "compute"),
                  ("dr_sm", "Secrets replicas", "secrets_manager", "sec"), ("dr_kms", "KMS multi-Region keys", "key_management_service", "sec"),
                  ("dr_waf", "WAF web ACL (idle)", "waf", "sec"), ("dr_cw", "CloudWatch + GuardDuty", "cloudwatch_2", "mgmt"),
                  ("dr_vpn", "Site-to-Site VPN (DR)", "site_to_site_vpn", "net")]
        for i, (cid, txt, res, cat) in enumerate(dr_reg):
            d.icon(cid, txt, 2320 + (i % 4) * 170, 1130 + (i // 4) * 120, res=res, cat=cat, parent="dr", final=True)

    # edges: explicit waypoints keep lines off labels
    d.edge("users", "r53", "DNS", exit=(1, 0), entry=(0, 0.5), pts=[(330, 140), (330, 114)])
    d.edge("users", "waf", "HTTPS", exit=(1, 0.5), entry=(0.5, 0), pts=[(434, 164)])
    d.edge("users", "idp", "SSO", exit=(0, 0.5), entry=(0, 0.5), pts=[(100, 164), (100, 304)])
    d.edge("saas", "waf", "webhooks", exit=(1, 0.5), entry=(0, 0.5), pts=[(380, 444), (380, 274)])
    d.edge("waf", "alb_pub", "", exit=(1, 0.75), entry=(0.5, 0), pts=[(724, 286)])
    d.edge("alb_pub", "web_a", "HTTPS", lx=-0.8, exit=(1, 0.5), entry=(0.5, 0), pts=[(790, 514), (790, 640), (724, 640)])
    d.edge("alb_pub", "ingest_a", "", exit=(1, 0.5), entry=(0.5, 0), pts=[(790, 514), (790, 640), (874, 640)])
    d.edge("alb_int", "ingest_a", "", exit=(0, 0.5), entry=(0.5, 0), pts=[(830, 514), (830, 640), (874, 640)])
    d.edge("vgw", "alb_int", "events, CMDB feeds" + (", discovery" if final else ""), exit=(0.5, 0), entry=(1, 0.5), lx=-0.5,
           pts=[(564, 607), (1010, 607), (1010, 514)])
    d.edge("monitoring", "collector", "", exit=(0, 0.5), entry=(1, 0.5))
    d.edge("collector", "cgw", "", exit=(0.5, 0), entry=(0.5, 1))
    d.edge("cgw", "vpn", "IPsec", exit=(1, 0.5), entry=(0, 0.5), pts=[(340, 634), (340, 584)])
    d.edge("vpn", "vgw", "", exit=(1, 0.5), entry=(0, 0.5), pts=[(470, 584), (470, 724)])
    d.edge("dxrouter", "dx", "BGP", final=True, exit=(1, 0.5), entry=(0, 0.5), pts=[(350, 1024), (350, 784)])
    d.edge("dx", "vgw", "private VIF", final=True, exit=(1, 0.5), entry=(0, 0.75), pts=[(490, 784), (490, 736)])
    d.edge("nata", "igw", "egress", exit=(0.5, 0), entry=(0.5, 1))
    d.edge("appa", "rds", "SQL, pooled (all services)", lx=0.5, exit=(0.958, 1), entry=(0.5, 0), pts=[(1110, 1098), (724, 1098)])
    d.edge("rds", "rds_sb", "sync (Multi-AZ)", dashed=True, exit=(0.25, 1), entry=(0.5, 1), pts=[(712, 1226), (1244, 1226)])
    d.edge("rds", "rds_rr", "", dashed=True, final=True, exit=(0.5, 1), entry=(0.5, 1), pts=[(724, 1238), (1764, 1238)])
    d.edge("redis_a", "redis_b", "", dashed=True, final=True, exit=(0.5, 1), entry=(0.5, 1), pts=[(994, 1212), (1514, 1212)])
    d.edge("rds", "dr_rds", "cross-region async replica (RPO <= 15 min)", dashed=True, final=True, exit=(0.75, 1), entry=(0, 0.5),
           pts=[(736, 1270), (2240, 1270), (2240, 854)])
    d.edge("r53", "dr_alb", "failover record", dashed=True, final=True, exit=(0.5, 0), entry=(0, 0.5),
           pts=[(624, 75), (2240, 75), (2240, 444)])

    d.label("caption", ("<b>What this proves:</b> " + (
        "the final product is the MVP topology plus a third AZ, Redis, a reporting replica, Direct Connect and a pilot-light DR region in ca-west-1 "
        "(cross-region RDS replica + replicated backups for RPO 15 min; IaC scale-up of ECS for RTO 4 h). Every icon maps 1:1 to a cost line in deliverable 8."
        if final else
        "the MVP runs on one Multi-AZ RDS PostgreSQL instance and stateless Fargate services in 2 AZs, with no broker, search cluster or Redis. "
        "On-prem events arrive over Site-to-Site VPN to an internal ALB. Every icon maps 1:1 to a cost line in deliverable 7.")),
        20, 1900, 1600, 50, size=11, align="left")
    bad = d.check_overlaps()
    n = d.write(3060 if final else 1760, 1980)
    return d.name, n, bad


# ----------------------------------------------------------------------------------------------- logical
def logical(final):
    d = Diagram("logical-final" if final else "logical-mvp", "Logical design - " + ("Final" if final else "MVP"), final)
    d.label("title", "Helix replacement - logical design, " + ("FINAL product" if final else "MVP"), 20, 10, 1200, 30, size=18, bold=True, align="left")
    for cid, txt, x in (("h1", "Actors and sources", 40), ("h2", "Edge (ALB + WAF)", 330), ("h3", "Application services (ECS)", 620),
                        ("h4", "Platform interfaces", 1000), ("h5", "Data plane", 1370)):
        d.label(cid, f"<b>{txt}</b>", x, 50, w=260, h=24, size=12, align="left")

    actors = [("a_agents", "Analysts / agents (browser)", False), ("a_portal", "Requesters: self-service portal (10,000 named)", True),
              ("a_mon", "On-prem monitoring -> event collector (spool)", False), ("a_saas", "SaaS webhooks", False),
              ("a_idp", "Corporate IdP (SAML/OIDC)", False), ("a_scan", "On-prem discovery scanners", True),
              ("a_helix", "BMC Helix exports (import, history)", False)]
    for i, (cid, txt, fin) in enumerate(actors):
        d.box(cid, txt, 40, 90 + i * 100, 240, 60, final=fin, fill="#F5F5F5", stroke="#666666", align="center")
    d.icon("a_eb", "Amazon EventBridge (CloudWatch alarms)", 136, 800, res="eventbridge", cat="integ")

    d.box("edge_ui", "<b>Web UI (SPA)</b><br>SSO via OIDC/SAML<br>live updates over SSE", 330, 90, 240, 90)
    d.box("edge_ingest", "<b>ingest-api</b><br>schema + size check (<=64 KB)<br>normalize, dedup_key<br>admission control: 429/503 + Retry-After<br>idempotency (source_event_id)",
          330, 300, 240, 130)

    d.box("web", "<b>web-api</b><br>Incident | Knowledge (basic) | CMDB browse | Admin | Auth/SSO | SSE fan-out", 620, 90, 320, 90)
    d.box("web_fin", "<b>web-api modules (Final)</b><br>Problem | Change + CAB | Request + catalog/portal | Knowledge lifecycle | SLM admin | Asset | Service models",
          620, 195, 320, 75, final=True)
    d.box("proc", "<b>event-processor</b><br>batch claim (SKIP LOCKED) -> coalesce by dedup_key -> alert upsert -> correlation (advisory lock) -> incident create/attach, one transaction",
          620, 300, 320, 105)
    d.box("disp", "<b>dispatcher</b><br>outbox -> email (SES), chat/paging webhooks, batched NOTIFY for UI; SLA timers; partition upkeep", 620, 420, 320, 80)
    d.box("cmdb", "<b>cmdb-sync</b><br>Helix CMDB / CSV import, AWS Config + cloud APIs, vCenter/SCCM APIs (single source per CI class)", 620, 515, 320, 80)
    d.box("wf", "<b>workflow-engine</b><br>form + workflow definitions (versioned), approvals, SLM calendars and timers", 620, 610, 320, 70, final=True)
    d.box("recon", "<b>discovery-recon</b><br>scan ingest, identification rules, attribute precedence, service-model impact", 620, 695, 320, 70, final=True)
    d.box("rpt", "<b>reporting-svc</b><br>dashboards, scheduled reports on read replica", 620, 780, 320, 55, final=True)
    d.box("arch", "<b>archiver</b><br>partition > 13 months -> Parquet in S3 -> drop", 620, 850, 320, 55, final=True)
    d.box("mig", "<b>migration-runner</b> (time-boxed)<br>Helix history -> hist schema + S3", 620, 920, 320, 55, final=True)

    iface = ("<b>Interfaces (swap without app changes)</b><br>"
             "SessionStore: Postgres table + in-process cache" + (" -> <font color='#C00000'>Redis</font>" if final else "") + "<br>"
             "Cache: in-process + NOTIFY invalidation" + (" -> <font color='#C00000'>Redis L2 + pub/sub</font>" if final else "") + "<br>"
             "PubSub (UI): LISTEN/NOTIFY" + (" -> <font color='#C00000'>Redis pub/sub</font>" if final else "") + "<br>"
             "Presence: UNLOGGED table, 30 s heartbeat" + (" -> <font color='#C00000'>Redis TTL keys</font>" if final else "") + "<br>"
             "RateLimiter: in-process token bucket" + (" -> <font color='#C00000'>Redis</font>" if final else "") + "<br>"
             "<b>Always Postgres:</b> Queue/Outbox (SKIP LOCKED), Dedup (ON CONFLICT), Locks (advisory), Timers, Audit")
    d.box("iface", iface, 1000, 90, 320, 230, fill="#E1D5E7", stroke="#9673A6", size=10)

    d.group("pg", "Amazon RDS for PostgreSQL 17 (system of record, queue, search)", "plain", 1370, 80, 460, 560, fill="#F8F0FA")
    d.icon("pg_icon", "RDS PostgreSQL Multi-AZ", 1390, 110, res="rds", cat="db", parent="pg")
    schemas = [("s_core", "core: outbox, session, presence, audit (partitioned), users/groups", False),
               ("s_evt", "evt: event (monthly partitions, typed + jsonb), alert (dedup), maintenance_window", False),
               ("s_itsm", "itsm: incident, work_note (tsvector + pg_trgm)", False), ("s_kb", "kb: article (tsvector)", False),
               ("s_cmdb", "cmdb: ci (typed + jsonb), ci_relationship, ci_class", False),
               ("s_fin", "wf, slm, asset, disc (scan_result partitions), cmdb reconciliation, service models, rpt, hist (Helix history)", True)]
    for i, (cid, txt, fin) in enumerate(schemas):
        d.box(cid, txt, 1530, 100 + i * 85, 285, 70, parent="pg", final=fin, fill="#FFFFFF", stroke="#C925D1", size=10)
    d.icon("rr", "RDS read replica (reporting)", 1420, 300, res="rds", cat="db", parent="pg", final=True)
    d.icon("redis", "ElastiCache for Redis OSS (sessions, L2 cache, pub/sub, presence, rate limits)", 1440, 690, res="elasticache", cat="db", final=True)
    d.icon("s3", "Amazon S3 (attachments" + (", event archive Parquet)" if final else ")"), 1640, 690, res="s3", cat="storage")
    d.icon("athena", "Athena (query archive)", 1640, 830, res="athena", cat="analytics", final=True)
    d.icon("ses", "Amazon SES (email)", 1040, 400, res="simple_email_service", cat="sec")
    d.box("chat", "Chat / paging webhooks (Teams, on-call tool)", 1000, 520, 240, 50, fill="#F5F5F5", stroke="#666666", align="center")

    d.edge("a_agents", "edge_ui", "HTTPS")
    d.edge("a_portal", "edge_ui", "HTTPS", final=True)
    d.edge("a_mon", "edge_ingest", "VPN")
    d.edge("a_saas", "edge_ingest", "")
    d.edge("a_eb", "edge_ingest", "API destination")
    d.edge("a_idp", "edge_ui", "SSO", dashed=True)
    d.edge("a_scan", "recon", "scan results", final=True)
    d.edge("a_helix", "cmdb", "import")
    d.edge("a_helix", "mig", "history", final=True)
    d.edge("edge_ui", "web", "")
    d.edge("edge_ingest", "proc", "INSERT event + outbox (1 tx)")
    d.edge("web", "iface", "")
    d.edge("iface", "pg_icon", "")
    d.edge("proc", "pg_icon", "")
    d.edge("disp", "ses", "")
    d.edge("disp", "chat", "")
    d.edge("iface", "redis", "Final impl", final=True)
    d.edge("arch", "s3", "Parquet", final=True)
    d.edge("s3", "athena", "", final=True)
    d.edge("pg_icon", "rr", "async", dashed=True, final=True)
    legend(d, 40, 900 if final else 900, infra=False)
    d.label("caption", "<b>What this proves:</b> " + (
        "every final module lands as a service or schema next to the MVP ones; Redis arrives only behind the existing interfaces, while queueing, "
        "dedup, locks and timers stay transactional in Postgres. No broker or search cluster is introduced."
        if final else
        "the MVP needs only Postgres, S3, SES and EventBridge: ingest, dedup, correlation and incident creation share one database transaction, "
        "and sessions, cache, pub/sub and rate limits are Postgres or in-process behind swap-ready interfaces."),
        40, 1080, 1700, 50, size=11, align="left")
    bad = d.check_overlaps()
    n = d.write(1880, 1160)
    return d.name, n, bad


if __name__ == "__main__":
    for fn in (infra, logical):
        for final in (False, True):
            name, n, bad = fn(final)
            print(f"{name}: {n} cells, overlaps: {bad if bad else 'none'}")
