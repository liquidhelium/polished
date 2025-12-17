from typing import List, Dict

def align_subtitles(source_subs: List[Dict], target_subs: List[Dict]) -> List[Dict]:
    """
    Aligns source and target subtitles based on time overlap.
    Returns a list of blocks, where each block contains a list of source subs and target subs.
    
    Structure:
    [
        {
            "source": [sub1, sub2],
            "target": [sub1]
        },
        ...
    ]
    """
    
    # If no timestamps (e.g. plain text), just map line by line or put all in one block?
    # If one side has 0 timestamps (all 0.0), we can't do time alignment.
    # Fallback: Line by line if counts match, otherwise big chunk?
    # For now, assume valid timestamps if SRT.
    
    if not source_subs or not target_subs:
        return [{"source": source_subs, "target": target_subs}]

    # Check if we have valid timestamps (sum > 0)
    has_source_time = any(s['end_seconds'] > 0 for s in source_subs)
    has_target_time = any(t['end_seconds'] > 0 for t in target_subs)
    
    if not has_source_time or not has_target_time:
        # Fallback: simple index alignment or just dump everything
        # Let's try to align by index as much as possible
        blocks = []
        max_len = max(len(source_subs), len(target_subs))
        for i in range(max_len):
            s = [source_subs[i]] if i < len(source_subs) else []
            t = [target_subs[i]] if i < len(target_subs) else []
            blocks.append({"source": s, "target": t})
        return blocks

    aligned_blocks = []
    
    s_idx = 0
    t_idx = 0
    
    while s_idx < len(source_subs) and t_idx < len(target_subs):
        current_block = {"source": [], "target": []}
        
        # Start with the current source
        s_sub = source_subs[s_idx]
        current_block["source"].append(s_sub)
        s_idx += 1
        
        # Find all targets that overlap with this source
        # Overlap definition: not (End_A < Start_B or Start_A > End_B)
        # But we need to handle the "chain reaction" (connected components)
        
        # We need a set of indices for this block
        block_s_indices = {s_sub['index']}
        block_t_indices = set()
        
        # Expand the block until no more overlapping items are found
        changed = True
        while changed:
            changed = False
            
            # 1. Find targets overlapping with ANY source in the current block
            # We only need to check targets starting from t_idx (and maybe a bit back if we missed some, 
            # but assuming sorted, we just move forward)
            
            # Actually, we need to be careful not to re-add already processed targets.
            # Let's keep a local pointer for this block expansion
            
            # Check targets against current block's time range
            # Current block time range:
            block_start = min(s['start_seconds'] for s in current_block["source"])
            block_end = max(s['end_seconds'] for s in current_block["source"])
            
            # Expand targets
            # We scan from t_idx forward
            temp_t_idx = t_idx
            while temp_t_idx < len(target_subs):
                t_sub = target_subs[temp_t_idx]
                
                # Optimization: if target starts way after block ends, stop?
                # No, because block might expand later.
                # But if target starts after block ends, it currently doesn't overlap.
                # However, if we add a source later that extends block_end, this target might overlap.
                
                # Check overlap with ANY source in block
                is_overlapping = False
                for src in current_block["source"]:
                    if not (src['end_seconds'] < t_sub['start_seconds'] or src['start_seconds'] > t_sub['end_seconds']):
                        is_overlapping = True
                        break
                
                if is_overlapping:
                    if t_sub not in current_block["target"]:
                        current_block["target"].append(t_sub)
                        block_t_indices.add(t_sub['index'])
                        changed = True
                        # Update block range? No, block range is derived from sources AND targets?
                        # The requirement says: "Align based on time".
                        # If S1 overlaps T1, they are together.
                        # If T1 also overlaps S2, then S2 must be in the same block.
                        # So we need to expand Sources based on Targets too.
                
                # If target is completely past the current block sources, we can maybe stop checking for this pass?
                # But we can't be sure until we finish expanding sources.
                # Let's just check a window.
                if t_sub['start_seconds'] > block_end + 5.0: # 5 seconds buffer
                    break
                    
                temp_t_idx += 1
            
            # 2. Find sources overlapping with ANY target in the current block
            if current_block["target"]:
                block_t_start = min(t['start_seconds'] for t in current_block["target"])
                block_t_end = max(t['end_seconds'] for t in current_block["target"])
                
                temp_s_idx = s_idx
                while temp_s_idx < len(source_subs):
                    s_sub_next = source_subs[temp_s_idx]
                    
                    is_overlapping = False
                    for tgt in current_block["target"]:
                        if not (tgt['end_seconds'] < s_sub_next['start_seconds'] or tgt['start_seconds'] > s_sub_next['end_seconds']):
                            is_overlapping = True
                            break
                    
                    if is_overlapping:
                        if s_sub_next not in current_block["source"]:
                            current_block["source"].append(s_sub_next)
                            block_s_indices.add(s_sub_next['index'])
                            changed = True
                            # Update s_idx so we don't process it again as a "new block starter"
                            s_idx = temp_s_idx + 1
                    
                    if s_sub_next['start_seconds'] > block_t_end + 5.0:
                        break
                        
                    temp_s_idx += 1

        # Sort items in block by index/time
        current_block["source"].sort(key=lambda x: x['index'])
        current_block["target"].sort(key=lambda x: x['index'])
        
        # Update t_idx to skip processed targets
        # We need to find the first target that is NOT in this block and is after the last one in this block
        if current_block["target"]:
            last_t_index = current_block["target"][-1]['index']
            # Assuming targets are sorted by index, we can just set t_idx to the one after the last used one
            # But we need to be careful if we skipped some targets in between (unlikely if sorted by time)
            # Let's just increment t_idx until we find one not in block_t_indices
            while t_idx < len(target_subs) and target_subs[t_idx]['index'] in block_t_indices:
                t_idx += 1
        
        aligned_blocks.append(current_block)
        
        # If we ran out of sources but still have targets, we need to handle them?
        # The loop condition is s_idx < len.
        
    # Handle remaining items
    while s_idx < len(source_subs):
        aligned_blocks.append({"source": [source_subs[s_idx]], "target": []})
        s_idx += 1
        
    while t_idx < len(target_subs):
        # Try to attach to last block if it overlaps?
        # Or just append as orphan
        aligned_blocks.append({"source": [], "target": [target_subs[t_idx]]})
        t_idx += 1

    return aligned_blocks
