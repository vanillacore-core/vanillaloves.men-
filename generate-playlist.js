#!/usr/bin/env node
// Scans the songs folder and writes songs/playlist.json.
// Usage: node generate-playlist.js [songs-folder]   (default: ./songs)
// Add it to your build, e.g. "prebuild": "node generate-playlist.js public/songs"
const fs = require('fs');
const path = require('path');

const dir = path.resolve(process.argv[2] || 'songs');
const AUDIO = /\.(mp3|m4a|aac|ogg|oga|opus|wav|flac|weba)$/i;

const files = fs.readdirSync(dir)
  .filter(f => AUDIO.test(f))
  .sort((a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' }));

fs.writeFileSync(path.join(dir, 'playlist.json'), JSON.stringify(files.map(file => ({ file })), null, 2));
console.log(`Wrote ${files.length} songs to ${path.join(dir, 'playlist.json')}`);
