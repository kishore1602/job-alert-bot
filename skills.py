"""Edit this file to change what the bot looks for. No personal details here."""

# Skills to match. Left: name shown in the alert. Right: pattern searched in the job post.
MY_SKILLS = {
    "TCP/IP": r"tcp\s*/\s*ip|\btcp\b", "IPv4/IPv6": r"\bipv[46]\b", "UDP": r"\budp\b",
    "DHCP": r"\bdhcp\b", "DNS": r"\bdns\b", "NAT": r"(?-i:\bNAT\b)", "OSPF": r"\bospf\b",
    "BGP": r"\bbgp\b", "VLAN": r"\bvlans?\b", "STP": r"(?-i:\bR?STP\b)|spanning.tree",
    "ACLs": r"(?-i:\bACLs?\b)|access control lists?", "Routing": r"\brouting\b|\brouters?\b",
    "Switching": r"\bswitching\b|\bswitches\b", "Subnetting": r"\bsubnet", "VPN": r"\bvpns?\b",
    "LAN/WAN": r"(?-i:\bW?LANs?\b|\bWANs?\b)", "SNMP": r"\bsnmp\b", "OSI Model": r"(?-i:\bOSI\b)",
    "Python": r"\bpython\b", "Netmiko": r"\bnetmiko\b", "Ansible": r"\bansible\b",
    "Bash": r"\bbash\b|shell script", "C/C++": r"\bc\+\+|\bc/c\+\+", "Jinja2": r"\bjinja",
    "REST APIs": r"\brest(?:ful)?[ -]?apis?\b", "Wireshark": r"\bwireshark\b|\btcpdump\b|packet capture",
    "NetFlow/sFlow": r"\bnetflow\b|\bsflow\b", "iPerf": r"\biperf", "Nmap": r"\bnmap\b",
    "Jira": r"\bjira\b", "NetBox": r"\bnetbox\b", "Linux": r"\blinux\b|\bunix\b",
    "Windows": r"(?-i:\bWindows\b)", "Arista": r"\barista\b", "Cisco": r"\bcisco\b",
    "VMware": r"\bvmware\b|\bvsphere\b", "Git": r"\bgit(?:hub|lab)?\b", "CCNA": r"\bccna\b",
    "Network monitoring": r"network monitoring|monitoring tools", "Troubleshooting": r"\btroubleshoot",
}

# Other common skills. They count toward the total when scoring a post.
OTHER_SKILLS = {
    "Juniper": r"\bjuniper\b|\bjunos\b", "Palo Alto": r"palo alto networks|palo alto firewall|\bpan-?os\b",
    "Fortinet": r"\bfortinet\b|\bfortigate\b", "F5/Load balancers": r"(?-i:\bF5\b)|load balanc",
    "CCNP": r"\bccnp\b", "CCIE": r"\bccie\b", "MPLS": r"\bmpls\b", "SD-WAN": r"\bsd-?wan\b",
    "EVPN/VXLAN": r"\bevpn\b|\bvxlan\b", "IS-IS": r"(?-i:\bIS-?IS\b)", "AWS": r"\baws\b|amazon web services",
    "Azure": r"\bazure\b", "GCP": r"\bgcp\b|google cloud", "Terraform": r"\bterraform\b",
    "Kubernetes": r"\bkubernetes\b|\bk8s\b", "Docker": r"\bdocker\b", "Splunk": r"\bsplunk\b",
    "ServiceNow": r"\bservicenow\b", "Active Directory": r"active directory", "Microsoft 365": r"\bm365\b|office 365|microsoft 365",
    "Fiber/optical": r"\bfiber\b|\bdwdm\b|optical transport", "VoIP": r"\bvoip\b|\bsip trunk", "Wi-Fi/RF": r"\bwi-?fi\b|802\.11|(?-i:\bRF\b)",
    "PowerShell": r"\bpowershell\b", "Java": r"\bjava\b", "JavaScript": r"\bjavascript\b|\btypescript\b",
    "React": r"\breact(?:\.?js)?\b", "Node": r"\bnode\.?js\b", "Go": r"\bgolang\b", "Rust": r"(?-i:\bRust\b)", "C#/.NET": r"\bc#|\.net\b",
    "SQL": r"\bsql\b|\bpostgres|\bmysql\b", "Spark/Hadoop": r"\bspark\b|\bhadoop\b", "Machine learning": r"machine learning|\bpytorch\b|\btensorflow\b",
    "CI/CD": r"\bci/cd\b|\bjenkins\b", "Prometheus/Grafana": r"\bprometheus\b|\bgrafana\b", "SIEM": r"(?-i:\bSIEM\b)",
    "Salesforce": r"\bsalesforce\b", "Tableau/Power BI": r"\btableau\b|power bi", "Excel": r"(?-i:\bExcel\b)",
    "CAD": r"(?-i:\bCAD\b)|\bsolidworks\b|\bautocad\b", "Embedded/FPGA": r"\bfpga\b|\bverilog\b|\bembedded\b|\bfirmware\b", "MATLAB": r"\bmatlab\b",
}

# Titles that are always sent, whatever the match score.
NETWORK_TITLE = (r"\bnetwork(?:s|ing)?\b|\bnoc\b|\btelecom|\bsd-?wan\b|\bconnectivity\b|\bwireless\b|"
                 r"\binfrastructure (?:engineer|technician|analyst|administrator|support|operations)|"
                 r"\bdata ?cent(?:er|re) (?:\w+ )?(?:technician|engineer|operations)|\bfield (?:network|service network|it)\b|"
                 r"\bfirewall\b|\brouting\b|\bccna\b")
# "Network" in a different sense. These must pass the match score like any other job.
NOT_IT_NETWORK = (r"interconnect|\basics?\b|\bfpga\b|wireless charging|(?:\bai|\bml|machine learning|data|eda) infrastructure|\bavionics|"
                  r"provider network|network (?:contract|development|partnership|growth|adequacy)|partner(?:ship)? network|"
                  r"neural network|(?:ad|creator|affiliate|broker|dealer|retail|payer|pharmacy|clinical|hospital|logistics|supply|talent) network")

MATCH_PERCENT = 70      # other jobs need at least this match
MIN_SKILLS_FOUND = 4    # ...and at least this many skills named in the post, so one keyword is not "100%"

# Workday allows few requests, so only these titles are opened there: networking, plus entry-level IT and systems jobs.
WORKDAY_TITLE = (NETWORK_TITLE + r"|\bccn[ap]\b|help ?desk|service desk|desktop support|systems? (?:administrator|admin|engineer)|"
                 r"\bit (?:support|technician|specialist|analyst|engineer|operations)|technical support|cloud (?:support|operations|engineer)|"
                 r"security (?:analyst|operations|engineer)|associate (?:\w+ )?engineer|\bengineer (?:i|1)\b|operations cent")
