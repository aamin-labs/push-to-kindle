-- Replace embedded video and audio with links. Kindle cannot play them, and
-- pandoc would otherwise download them into the EPUB, exceeding email limits.

local MEDIA_EXTENSIONS = {
  mp4 = true, m4v = true, mpg4 = true, mov = true, webm = true, ogv = true,
  mp3 = true, m4a = true, wav = true, ogg = true,
}

local function media_link(src, is_audio)
  return pandoc.Link(is_audio and "Listen to audio" or "Watch video", src)
end

local function replacement(raw)
  if not raw.format:match("^html") then
    return nil
  end
  local tag = raw.text:match("^%s*</?(%a+)")
  tag = tag and tag:lower()
  if tag ~= "video" and tag ~= "audio" and tag ~= "source" then
    return nil
  end
  local src = raw.text:match('%ssrc%s*=%s*"([^"]+)"')
    or raw.text:match("%ssrc%s*=%s*'([^']+)'")
  if src then
    return media_link((src:gsub("&amp;", "&")), tag == "audio")
  end
  return {}
end

function RawInline(raw)
  return replacement(raw)
end

function RawBlock(raw)
  local result = replacement(raw)
  if result and result.t == "Link" then
    return pandoc.Para({ result })
  end
  return result
end

-- pandoc also embeds ![](clip.mp4) as a video.
function Image(image)
  local extension = image.src:gsub("[?#].*$", ""):match("%.(%w+)$")
  if extension and MEDIA_EXTENSIONS[extension:lower()] then
    return media_link(image.src)
  end
end
