"""Windows-only local notifications. Only status messages are passed in."""
import os,sys,re
from paths import STATE
from pathlib import Path
for var,part,file in [('TCL_LIBRARY','tcl8.6','init.tcl'),('TK_LIBRARY','tk8.6','tk.tcl')]:
    folder=Path(sys.base_prefix)/'tcl'/part
    if (folder/file).is_file():os.environ[var]=str(folder)
import tkinter as tk
import winsound
root=tk.Tk()
test='--test-window' in sys.argv[3:]
token=sys.argv[2]
if not re.fullmatch('[0-9a-f]{24}',token):raise ValueError('invalid acknowledgement')
payment='--payment' in sys.argv[2:]
if test:root.withdraw()
root.title('CP33 · 请立即核对小芒订单' if payment else 'CP33 · 普通票可买')
root.attributes('-topmost',True)
root.resizable(False,False)
root.configure(bg='#f4f6fa')
tk.Label(root,text='CP33    上海    /    普通票    /    108 元 × 1',font=('Microsoft YaHei UI',11,'bold'),bg='#164842',fg='white',padx=20,pady=12).pack(fill='x')
tk.Label(root,text=sys.argv[1],font=('Microsoft YaHei UI',12),justify='left',bg='#f4f6fa',fg='#14233b',wraplength=440,padx=20,pady=20).pack()
tk.Button(root,text='知道了',command=root.destroy,width=12).pack(pady=(0,15))
root.update()
if test:
    if root.winfo_exists() and root.winfo_reqwidth()>40:
        (STATE/('notify-'+token)).touch()
    root.destroy()
else:
    if root.winfo_viewable():(STATE/('notify-'+token)).touch()
    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    if payment:
        # Remind only after a confirmed pending order.
        for delay in (8000,20000):
            root.after(delay,lambda: winsound.MessageBeep(winsound.MB_ICONEXCLAMATION))
    else:root.after(120000,root.destroy)
    root.mainloop()
