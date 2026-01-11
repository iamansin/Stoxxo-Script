#!/bin/bash
# Unix shell script to create distribution packages
# Usage: ./package.sh [version]
# Example: ./package.sh 1.0.1

# Default version
VERSION="${1:-1.0.0}"

echo "Creating distribution package version $VERSION..."
echo

python3 create_distribution.py "$VERSION"

if [ $? -eq 0 ]; then
    echo
    echo "Distribution package created successfully!"
else
    echo
    echo "Failed to create distribution package."
    exit 1
fi
