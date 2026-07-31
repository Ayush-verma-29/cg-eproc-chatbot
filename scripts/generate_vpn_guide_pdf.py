import os
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

def generate_pdf():
    pdf_path = "CG_Chatbot_VPN_SSH_Guide.pdf"
    doc = SimpleDocTemplate(pdf_path, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#0f172a'),
        alignment=0,
        spaceAfter=10
    )

    subtitle_style = ParagraphStyle(
        'DocSubTitle',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#475569'),
        spaceAfter=15
    )

    section_style = ParagraphStyle(
        'DocSection',
        parent=styles['Heading2'],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=12,
        spaceAfter=6,
        fontName='Helvetica-Bold'
    )

    normal_style = ParagraphStyle(
        'DocNormal',
        parent=styles['Normal'],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#334155')
    )

    code_style = ParagraphStyle(
        'CodeSnippet',
        parent=styles['Normal'],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#0f172a'),
        fontName='Courier-Bold',
        backColor=colors.HexColor('#f1f5f9'),
        borderColor=colors.HexColor('#cbd5e1'),
        borderWidth=1,
        borderPadding=6,
        spaceBefore=4,
        spaceAfter=8
    )

    story = []

    story.append(Paragraph("CG e-Procurement Chatbot — VPN & SSH Quick Guide", title_style))
    story.append(Paragraph("Quick reference guide for connecting to Government VPN, SSH server with port forwarding, and accessing the chatbot widget.", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#e2e8f0'), spaceAfter=15))

    # 1. VPN Setup
    story.append(Paragraph("1. Step 1: Connect to Government VPN (Terminal 1)", section_style))
    story.append(Paragraph("Open your terminal and run your VPN connection command:", normal_style))
    story.append(Paragraph("start-vpn", code_style))

    # 2. SSH Connection with Port Forwarding
    story.append(Paragraph("2. Step 2: SSH into Government Server with Port Forwarding (Terminal 2)", section_style))
    story.append(Paragraph("Open a new terminal and connect to the server with port forwarding enabled:", normal_style))
    story.append(Paragraph("ssh -i ~/.ssh/VM_SSH -L 0.0.0.0:8001:localhost:8001 cmit@172.16.32.88", code_style))
    story.append(Paragraph("<i>Note: The -L 0.0.0.0:8001:localhost:8001 flag forwards port 8001 to all network interfaces on your local machine, allowing other devices on your LAN to access the widget.</i>", normal_style))

    # 3. Start Chatbot Backend
    story.append(Paragraph("3. Step 3: Start Chatbot Backend Server (Inside SSH Session)", section_style))
    story.append(Paragraph("Inside your SSH terminal session on the VM, start the backend server:", normal_style))
    story.append(Paragraph("cd /home/cmit/project/cg-eproc-chatbot/backend<br/>source ../venv/bin/activate<br/>python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload", code_style))

    # 4. URLs & Endpoints
    story.append(Paragraph("4. Key Access URLs & Endpoints", section_style))
    
    url_data = [
        [Paragraph("<b>Resource</b>", normal_style), Paragraph("<b>URL / Address</b>", normal_style)],
        [Paragraph("Network Chat Widget", normal_style), Paragraph("<font color='#2563eb'><u>http://192.168.1.216:8001/static/chat-widget.html</u></font>", normal_style)],
        [Paragraph("Localhost Chat Widget", normal_style), Paragraph("<font color='#2563eb'><u>http://localhost:8001/static/chat-widget.html</u></font>", normal_style)],
        [Paragraph("Interactive Swagger API Docs", normal_style), Paragraph("<font color='#2563eb'><u>http://192.168.1.216:8001/docs</u></font>", normal_style)],
        [Paragraph("System Health Check Endpoint", normal_style), Paragraph("<font color='#2563eb'><u>http://192.168.1.216:8001/health</u></font>", normal_style)],
    ]
    
    table = Table(url_data, colWidths=[160, 340])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f8fafc')),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
    ]))
    story.append(table)

    # 5. Auto Deploy Service
    story.append(Paragraph("5. Step 5: Automated GitHub Deployment Service", section_style))
    story.append(Paragraph("To check or manage the GitHub Actions auto-deploy runner background service on the VM:", normal_style))
    story.append(Paragraph("cd /home/cmit/actions-runner<br/>sudo ./svc.sh status", code_style))

    doc.build(story)
    print("Updated CG_Chatbot_VPN_SSH_Guide.pdf successfully!")

if __name__ == "__main__":
    generate_pdf()
