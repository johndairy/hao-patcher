package opencore

import (
	"fmt"

	coreplist "github.com/lythka/hao/core/plist"
	"howett.net/plist"
)

const (
	nvAppleGUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
	nvMuxGUID   = "FA4CE28D-B62F-4C99-9CC3-6815686E30F9"
	dgpuPCIPath = "PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)"
	igpuPCIPath = "PciRoot(0x0)/Pci(0x2,0x0)"
)

var igpuBootKCBlocks = []string{
	"com.apple.driver.AppleMuxControl",
	"com.apple.driver.AGDCBacklightControl",
	"com.apple.driver.AppleBacklight",
}

// applyMBP82GPUMode configures exclusive igpu or dgpu NVRAM, DeviceProperties, and BootKC blocks in config.plist.
func applyMBP82GPUMode(rawCfg []byte, mode string) ([]byte, error) {
	if mode == "" {
		mode = "dgpu"
	}
	if mode != "igpu" && mode != "dgpu" {
		return nil, fmt.Errorf("unsupported MacBookPro8,2 GPU mode %q (expected dgpu or igpu)", mode)
	}
	var cfg map[string]any
	if _, err := plist.Unmarshal(rawCfg, &cfg); err != nil {
		return nil, err
	}
	ensureMap := func(parent map[string]any, key string) map[string]any {
		if m, ok := parent[key].(map[string]any); ok {
			return m
		}
		m := map[string]any{}
		parent[key] = m
		return m
	}
	nvram := ensureMap(cfg, "NVRAM")
	nvAdd := ensureMap(nvram, "Add")
	nvDel := ensureMap(nvram, "Delete")
	muxAdd := ensureMap(nvAdd, nvMuxGUID)
	appAdd := ensureMap(nvAdd, nvAppleGUID)

	ensureDel := func(guid, key string) {
		var list []any
		if cur, ok := nvDel[guid].([]any); ok {
			list = cur
		}
		for _, item := range list {
			if item == key {
				nvDel[guid] = list
				return
			}
		}
		nvDel[guid] = append(list, key)
	}
	ensureDel(nvMuxGUID, "gpu-power-prefs")
	ensureDel(nvAppleGUID, "gpu-policy")

	dp := ensureMap(cfg, "DeviceProperties")
	dpAdd := ensureMap(dp, "Add")
	dpDel := ensureMap(dp, "Delete")
	kernel := ensureMap(cfg, "Kernel")

	managed := map[string]bool{
		"com.apple.driver.AppleMuxControl":          true,
		"com.apple.driver.AGDCBacklightControl":     true,
		"com.apple.driver.AppleBacklight":           true,
		"com.apple.kext.AMDRadeonX3000":             true,
		"com.apple.driver.AppleIntelHD3000Graphics": true,
		"com.apple.driver.AppleIntelSNBGraphicsFB":  true,
	}
	var blocks []any
	if cur, ok := kernel["Block"].([]any); ok {
		for _, item := range cur {
			if m, ok := item.(map[string]any); ok {
				if id, _ := m["Identifier"].(string); managed[id] {
					continue
				}
			}
			blocks = append(blocks, item)
		}
	}

	if mode == "igpu" {
		muxAdd["gpu-power-prefs"] = []byte{0x01, 0x00, 0x00, 0x00}
		appAdd["gpu-policy"] = []byte{0x00}
		delete(dpAdd, igpuPCIPath)
		delete(dpDel, igpuPCIPath)
		dpAdd[dgpuPCIPath] = map[string]any{
			"IOName":     "Dortania Disabled Card",
			"class-code": []byte{0xFF, 0xFF, 0xFF, 0xFF},
			"device-id":  []byte{0xFF, 0xFF, 0x00, 0x00},
			"name":       "Dortania Disabled Card",
		}
		dpDel[dgpuPCIPath] = []any{"class-code", "device-id", "IOName", "name"}
		for _, bid := range igpuBootKCBlocks {
			blocks = append(blocks, map[string]any{
				"Arch":       "x86_64",
				"Comment":    "Exclusive igpu mode: disable " + bid + " in BootKC",
				"Enabled":    true,
				"Identifier": bid,
				"MaxKernel":  "",
				"MinKernel":  "20.0.0",
				"Strategy":   "Exclude",
			})
		}
	} else {
		muxAdd["gpu-power-prefs"] = []byte{0x00, 0x00, 0x00, 0x00}
		appAdd["gpu-policy"] = []byte{0x01}
		delete(dpAdd, dgpuPCIPath)
		delete(dpDel, dgpuPCIPath)
		delete(dpAdd, igpuPCIPath)
		delete(dpDel, igpuPCIPath)
	}
	kernel["Block"] = blocks
	return coreplist.WritePlist(cfg, false)
}
