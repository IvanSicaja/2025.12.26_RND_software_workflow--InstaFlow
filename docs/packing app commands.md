1. Make sure that venv you are using is not moved, renamed or corrupted. If so delete venv, create new one, delete .idea project folder, 
   and set up this new installed interpreter for your project in pycharm.
2. Install PyInstaller in your venv, otherwise it will use interpreter which already has it installed and it will make you a lot of troubles.
pip install pyinstaller
3. Navigate to the project root folder (the folder that contains main\ and publish\):
cd "C:\User..."
4. Create a standalone executable with icon
pyinstaller --onefile --windowed --name InstaFlow --icon=..\..\assets\media\icons\icon.ico --distpath publish\python-windows --workpath publish\python-windows\build --specpath publish\python-windows main\python\main.py


5. Optional for removing non necessary files -> run in pycharm terminal
Get-ChildItem -Path .\publish\python-windows -Recurse | Where-Object { $_.Extension -ne '.exe' } | Remove-Item -Force -Recurse