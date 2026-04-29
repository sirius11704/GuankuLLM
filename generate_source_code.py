import os

def collect_source_code(output_file, directories, extensions):
    total_lines = 0
    with open(output_file, 'w', encoding='utf-8') as outfile:
        for root_dir in directories:
            for root, dirs, files in os.walk(root_dir):
                for file in files:
                    if any(file.endswith(ext) for ext in extensions):
                        file_path = os.path.join(root, file)
                        try:
                            with open(file_path, 'r', encoding='utf-8') as infile:
                                content = infile.read()
                                line_count = content.count('\n') + 1
                                total_lines += line_count
                                
                                outfile.write(f"{'='*50}\n")
                                outfile.write(f"File: {file_path}\n")
                                outfile.write(f"{'='*50}\n\n")
                                outfile.write(content)
                                outfile.write("\n\n")
                        except Exception as e:
                            print(f"Skipping {file_path}: {e}")
    
    print(f"Total lines collected: {total_lines}")

if __name__ == "__main__":
    base_dir = os.getcwd()
    directories = [
        os.path.join(base_dir, 'backend', 'app'),
        os.path.join(base_dir, 'frontend', 'src'),
    ]
    extensions = ['.py', '.tsx', '.ts']
    output_file = os.path.join(base_dir, 'source_code_for_copyright.txt')
    
    collect_source_code(output_file, directories, extensions)
