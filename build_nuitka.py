import os
import sys
import subprocess
import shutil

def build():
    # Get the absolute path to the project root
    project_root = os.path.dirname(os.path.abspath(__file__))
    
    # Define the entry point
    entry_point = os.path.join(project_root, "main.py")
    
    # Output directory
    output_dir = os.path.join(project_root, "dist_nuitka")
    
    # Clean previous build
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
        
    print(f"Starting Nuitka build...")
    print(f"Project root: {project_root}")
    
    # Construct the Nuitka command
    # Note: You need to have nuitka installed in your environment
    # pip install nuitka
    # You also need a C compiler (like MinGW64 or MSVC)
    
    cmd = [
        sys.executable, "-m", "nuitka",
        "--standalone",
        "--onefile",  # Create a single executable file
        "--enable-plugin=pyside6",
        "--windows-disable-console",
        "--output-dir=" + output_dir,
        "--output-filename=PolishedLQA.exe",
        "--include-package=src", # Ensure src package is included
        entry_point
    ]
    
    print("Running command:", " ".join(cmd))
    
    try:
        subprocess.check_call(cmd)
        print("\nBuild complete successfully!")
        print(f"Executable created at: {os.path.join(output_dir, 'PolishedLQA.exe')}")
        
    except subprocess.CalledProcessError as e:
        print(f"\nBuild failed with error code {e.returncode}")
        sys.exit(1)
    except Exception as e:
        print(f"\nBuild failed: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    build()
