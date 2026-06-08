"""
Memory Engine V3 - 高性能纯内存引擎（MemoryNote3 通用版）
优化：
- 直接存储原始 dict，避免 6 万+ 对象创建开销
- 优先使用 ujson（如可用）加速 JSON 解析
- 预分配倒排索引，减少 dict resize
- 缓存排序结果（按时间倒序）
"""
import uuid
import time
from datetime import datetime
from typing import List, Dict, Set, Optional, Tuple, Callable, Any
import re

# JSON 库选择：ujson > orjson > json
try:
    import orjson as _json
    _json_mode = 'orjson'
    _json_loads = lambda b: _json.loads(b) if isinstance(b, (bytes, bytearray)) else _json.loads(b.encode('utf-8')) if isinstance(b, str) else _json.loads(b)
    _json_dumps = lambda obj: _json.dumps(obj).decode('utf-8')
    _json_load = None  # 用自定义实现
except ImportError:
    try:
        import ujson as _json
        _json_mode = 'ujson'
        _json_loads = _json.loads
        _json_dumps = _json.dumps
        _json_load = None
    except ImportError:
        import json as _json
        _json_mode = 'json'
        _json_loads = _json.loads
        _json_dumps = _json.dumps
        _json_load = None


# 数据来源类型
SOURCE_REFERENCE = 'reference'           # 参考库 / 静态词典（只读）
SOURCE_PERSONAL = 'personal'             # 个人经验/决策记录（可编辑删除）
SOURCE_DERIVED_RULE = 'derived_rule'     # 系统归纳的规则（可删除）
SOURCE_GAME_DATABASE = SOURCE_REFERENCE  # 兼容 MemoryNote2 旧数据


def _safe_str(value) -> str:
    """安全转为字符串"""
    if value is None:
        return ""
    return str(value)


def _safe_list(value) -> List[str]:
    """安全转为字符串列表"""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value if x is not None]
    return [str(value)]


def _tokenize(text: str) -> Set[str]:
    """分词：提取英文单词和中文字符"""
    if not text:
        return set()
    words = set(re.findall(r'[a-zA-Z_]+', text.lower()))
    chinese = re.findall(r'[\u4e00-\u9fff]', text)
    words.update(c.lower() for c in chinese)
    return words


class MemoryEngine:
    """
    纯内存记忆引擎 V2.1
    - 数据分层：reference / personal / derived_rule
    - 高性能：直接存储 dict，延迟创建对象
    - 自修复：引用完整性、索引自检、去重检测
    - 反馈闭环：决策反馈、规则归纳
    """
    
    __slots__ = ('_memories', '_types', '_tags', '_sources', 
                 '_inverted_index', '_dirty', '_save_callback',
                 '_decision_counter', '_loaded_count',
                 '_sorted_ids_cache')  # 排序缓存
    
    def __init__(self):
        self._memories: Dict[str, dict] = {}
        self._types: Dict[str, Set[str]] = {}
        self._tags: Dict[str, Set[str]] = {}
        self._sources: Dict[str, Set[str]] = {}
        self._inverted_index: Dict[str, Set[str]] = {}
        self._dirty = False
        self._save_callback: Optional[Callable] = None
        self._decision_counter = 0
        self._loaded_count = 0
        self._sorted_ids_cache: Optional[List[str]] = None  # 按时间倒序缓存
        
    # ==================== 数据加载/保存 ====================
    
    def load_from_file(self, filepath: str) -> Tuple[int, float]:
        """从 JSON 文件加载记忆。返回 (数量, 耗时秒)"""
        start = time.time()

        # 快速读取整个文件为 bytes（orjson 原生支持 bytes，ujson 也很快）
        try:
            with open(filepath, 'rb') as f:
                raw_bytes = f.read()
        except FileNotFoundError:
            return 0, time.time() - start

        # 解析 JSON - orjson 最快，ujson 次之，json 最慢
        try:
            if _json_mode == 'orjson':
                # orjson 直接接受 bytes
                data = _json.loads(raw_bytes)
            elif _json_mode == 'ujson':
                # ujson 也支持 bytes
                data = _json.loads(raw_bytes)
            else:
                # 标准 json 需要 str
                data = _json.loads(raw_bytes.decode('utf-8'))
        except Exception:
            return 0, time.time() - start

        if not isinstance(data, list):
            return 0, time.time() - start

        n = len(data)

        # 清空旧数据 / 重置缓存
        self._memories = {}
        self._types = {}
        self._tags = {}
        self._sources = {}
        self._inverted_index = {}
        self._sorted_ids_cache = None
        self._dirty = False

        if n == 0:
            self._loaded_count = 0
            return 0, time.time() - start

        # 预分配 (性能: dict 在已知大小时预先 resize 更快)
        memories = self._memories
        types_idx = self._types
        tags_idx = self._tags
        sources_idx = self._sources
        inv_idx = self._inverted_index

        # 用列表临时收集，最后一次性构建索引（减少 set.add 的 per-item 开销）
        # 但 Python 的 dict 实现已经很高效，这里直接逐行处理
        # 关键优化: 用局部变量引用，避免 self.xxx 的属性查找开销
        tokenize = _tokenize

        # 为了快速构建 inv_idx，我们用: word -> list of ids (再转 set)
        # 这样可以用 append 代替 set.add（append 更快），最后一次性转 set
        inv_collect: Dict[str, list] = {}

        for item in data:
            mid = item.get('id')
            if not mid:
                mid = str(uuid.uuid4())

            # source（兼容旧 game_database 标签）
            source = item.get('source')
            if not isinstance(source, str):
                source = SOURCE_PERSONAL
            elif source == 'game_database':
                source = SOURCE_REFERENCE
                item['source'] = source

            # type
            mtype = item.get('type', '')
            if not isinstance(mtype, str):
                mtype = str(mtype) if mtype is not None else ''

            # tags
            tags = item.get('tags', [])
            if not isinstance(tags, list):
                tags = []
            else:
                tags = [str(t) for t in tags if t is not None]

            # timestamp - 确保是字符串（用于排序）
            ts = item.get('timestamp', '')
            if not isinstance(ts, str):
                ts = str(ts) if ts is not None else ''

            # 存入原始 dict
            memories[mid] = item

            # type 索引
            if mtype:
                s = types_idx.get(mtype)
                if s is None:
                    s = set()
                    types_idx[mtype] = s
                s.add(mid)

            # source 索引
            if source:
                s = sources_idx.get(source)
                if s is None:
                    s = set()
                    sources_idx[source] = s
                s.add(mid)

            # tags 索引
            for tag in tags:
                if tag:
                    s = tags_idx.get(tag)
                    if s is None:
                        s = set()
                        tags_idx[tag] = s
                    s.add(mid)

            # 倒排索引 - 提取描述
            content = item.get('content')
            if isinstance(content, dict):
                desc = content.get('description', '') or ''
            elif isinstance(content, str):
                desc = content
            else:
                desc = item.get('description', '')
                if not isinstance(desc, str):
                    desc = ''

            # 如果已有 description 字段（扁平化结构），优先用它
            flat_desc = item.get('description')
            if isinstance(flat_desc, str) and flat_desc:
                desc = flat_desc

            text = desc
            if tags:
                text += ' ' + ' '.join(tags)

            if text:
                words = tokenize(text)
                if words:
                    for word in words:
                        lst = inv_collect.get(word)
                        if lst is None:
                            lst = []
                            inv_collect[word] = lst
                        lst.append(mid)

        # 把 inv_collect 转成 set 索引
        for word, id_list in inv_collect.items():
            # 小列表直接 set；大列表可以直接 set(list)
            inv_idx[word] = set(id_list)

        # 构建排序缓存（按时间倒序）
        try:
            self._sorted_ids_cache = sorted(
                memories.keys(),
                key=lambda i: memories[i].get('timestamp', ''),
                reverse=True
            )
        except Exception:
            self._sorted_ids_cache = list(memories.keys())

        self._loaded_count = n
        return n, time.time() - start
    
    def save_to_file(self, filepath: str) -> float:
        """保存记忆到 JSON 文件"""
        start = time.time()

        data = list(self._memories.values())

        temp_file = filepath + '.tmp'

        try:
            # orjson 返回 bytes，其他返回 str
            if _json_mode == 'orjson':
                raw = _json.dumps(data)
                with open(temp_file, 'wb') as f:
                    f.write(raw)
            else:
                # ujson / json: 写 str (需要 utf-8 编码)
                text = _json_dumps(data)
                with open(temp_file, 'w', encoding='utf-8') as f:
                    f.write(text)

            import os
            try:
                os.replace(temp_file, filepath)
            except Exception:
                import shutil
                shutil.copy2(temp_file, filepath)
                os.remove(temp_file)
        except Exception:
            # 兜底: 用标准 json
            import json as _fallback_json
            with open(temp_file, 'w', encoding='utf-8') as f:
                _fallback_json.dump(data, f, ensure_ascii=False, indent=2)
            import os
            try:
                os.replace(temp_file, filepath)
            except Exception:
                pass

        self._dirty = False
        return time.time() - start
    
    # ==================== CRUD 操作 ====================
    
    def get_memory_dict(self, memory_id: str) -> Optional[dict]:
        """获取原始 dict（快速读取）"""
        return self._memories.get(memory_id)
    
    def create_memory(self, description: str, type_: str = "", 
                     source: str = SOURCE_PERSONAL,
                     tags: List[str] = None,
                     structured: dict = None) -> str:
        """创建新记忆，返回 id"""
        mid = str(uuid.uuid4())
        tags = tags or []
        source = source if isinstance(source, str) else SOURCE_PERSONAL
        
        item = {
            'id': mid,
            'type': type_,
            'content': {
                'description': description,
                'structured': structured or {}
            },
            'timestamp': datetime.now().isoformat(),
            'source': source,
            'tags': tags,
            'links': []
        }
        
        self._memories[mid] = item
        
        # 更新索引
        if type_:
            self._types.setdefault(type_, set()).add(mid)
        if source:
            self._sources.setdefault(source, set()).add(mid)
        for tag in tags:
            if tag:
                self._tags.setdefault(tag, set()).add(mid)
        
        text = description
        if tags:
            text += ' ' + ' '.join(tags)
        if text:
            for word in _tokenize(text):
                self._inverted_index.setdefault(word, set()).add(mid)
        
        self._dirty = True
        self._sorted_ids_cache = None
        
        if source == SOURCE_PERSONAL:
            self._decision_counter += 1
            if self._decision_counter >= 100:
                self.trigger_rule_induction()
        
        return mid
    
    def update_memory(self, memory_id: str, **kwargs) -> bool:
        """更新记忆"""
        item = self._memories.get(memory_id)
        if item is None:
            return False
        
        source = item.get('source', SOURCE_PERSONAL)
        if source not in (SOURCE_PERSONAL, SOURCE_DERIVED_RULE):
            return False
        
        old_type = item.get('type', '')
        old_tags = item.get('tags', [])
        
        if 'type' in kwargs:
            item['type'] = kwargs['type']
        if 'description' in kwargs:
            content = item.get('content', {})
            if not isinstance(content, dict):
                content = {}
            content['description'] = kwargs['description']
            item['content'] = content
        if 'tags' in kwargs:
            item['tags'] = kwargs['tags']
        if 'structured' in kwargs:
            content = item.get('content', {})
            if not isinstance(content, dict):
                content = {}
            content['structured'] = kwargs['structured']
            item['content'] = content
        
        item['timestamp'] = datetime.now().isoformat()
        
        # 重建索引
        new_type = item.get('type', '')
        new_tags = item.get('tags', [])
        
        if new_type != old_type:
            if old_type and old_type in self._types:
                self._types[old_type].discard(memory_id)
                if not self._types[old_type]:
                    del self._types[old_type]
            if new_type:
                self._types.setdefault(new_type, set()).add(memory_id)
        
        if set(old_tags) != set(new_tags):
            old_tag_set = set(old_tags)
            new_tag_set = set(new_tags)
            for removed in old_tag_set - new_tag_set:
                if removed in self._tags:
                    self._tags[removed].discard(memory_id)
                    if not self._tags[removed]:
                        del self._tags[removed]
            for added in new_tag_set - old_tag_set:
                if added:
                    self._tags.setdefault(added, set()).add(memory_id)
            
            # 重建倒排索引
            content = item.get('content', {})
            desc = content.get('description', '') if isinstance(content, dict) else ''
            text = desc
            if new_tags:
                text += ' ' + ' '.join(new_tags)
            # 删除旧索引
            for word in list(self._inverted_index.keys()):
                self._inverted_index[word].discard(memory_id)
                if not self._inverted_index[word]:
                    del self._inverted_index[word]
            # 添加新索引
            if text:
                for word in _tokenize(text):
                    self._inverted_index.setdefault(word, set()).add(memory_id)
        
        self._dirty = True
        self._sorted_ids_cache = None
        return True
    
    def delete_memory(self, memory_id: str) -> bool:
        """删除记忆"""
        item = self._memories.get(memory_id)
        if item is None:
            return False
        
        source = item.get('source', SOURCE_PERSONAL)
        if source not in (SOURCE_PERSONAL, SOURCE_DERIVED_RULE):
            return False
        
        mtype = item.get('type', '')
        tags = item.get('tags', []) or []
        
        # 清理引用完整性
        for other in self._memories.values():
            other_links = other.get('links', [])
            if other_links and memory_id in other_links:
                other['links'] = [lid for lid in other_links if lid != memory_id]
                self._dirty = True
        self._sorted_ids_cache = None
        
        # 从索引移除
        if mtype and mtype in self._types:
            self._types[mtype].discard(memory_id)
            if not self._types[mtype]:
                del self._types[mtype]
        if source and source in self._sources:
            self._sources[source].discard(memory_id)
            if not self._sources[source]:
                del self._sources[source]
        for tag in tags:
            if tag in self._tags:
                self._tags[tag].discard(memory_id)
                if not self._tags[tag]:
                    del self._tags[tag]
        for word in list(self._inverted_index.keys()):
            self._inverted_index[word].discard(memory_id)
            if not self._inverted_index[word]:
                del self._inverted_index[word]
        
        del self._memories[memory_id]
        self._dirty = True
        self._sorted_ids_cache = None
        return True
    
    # ==================== 查询 ====================
    
    def _get_sorted_ids(self, candidates: Optional[Set[str]] = None) -> List[str]:
        """获取排序后的 id 列表，用缓存加速"""
        if candidates is None:
            # 全量查询 - 直接用排序缓存
            if self._sorted_ids_cache is not None:
                return self._sorted_ids_cache
            # 构建缓存
            result = sorted(
                self._memories.keys(),
                key=lambda i: self._memories[i].get('timestamp', ''),
                reverse=True
            )
            self._sorted_ids_cache = result
            return result

        # 部分查询 - 用候选集合过滤缓存
        if self._sorted_ids_cache is not None:
            # 快速过滤缓存
            return [i for i in self._sorted_ids_cache if i in candidates]

        # 退化: 无缓存时直接排序
        return sorted(
            candidates,
            key=lambda i: self._memories[i].get('timestamp', ''),
            reverse=True
        )

    def list_memories_paginated(self, type_filter: str = None,
                                tag_filter: str = None,
                                source_filter: str = None,
                                page: int = 1,
                                page_size: int = 50) -> Tuple[List[dict], int]:
        """分页列出记忆，返回 (列表, 总数)"""
        candidates: Optional[Set[str]] = None

        if type_filter:
            candidates = self._types.get(type_filter)
            if candidates is None:
                return [], 0

        if source_filter:
            src_ids = self._sources.get(source_filter)
            if src_ids is not None:
                candidates = src_ids if candidates is None else candidates & src_ids
            else:
                return [], 0

        if tag_filter:
            tag_ids = self._tags.get(tag_filter)
            if tag_ids is not None:
                candidates = tag_ids if candidates is None else candidates & tag_ids
            else:
                return [], 0

        # 获取排序后的 id
        sorted_ids = self._get_sorted_ids(candidates)

        total = len(sorted_ids)
        start = (page - 1) * page_size
        end = start + page_size
        page_ids = sorted_ids[start:end]

        # 直接返回原始 dict - 用局部变量加速
        memories = self._memories
        result = []
        for mid in page_ids:
            item = memories[mid]
            content = item.get('content')
            if isinstance(content, dict):
                desc = content.get('description', '') or ''
            elif isinstance(content, str):
                desc = content
            else:
                desc = item.get('description', '') or ''

            result.append({
                'id': item.get('id', mid),
                'type': item.get('type', ''),
                'description': desc,
                'timestamp': item.get('timestamp', ''),
                'source': item.get('source', SOURCE_PERSONAL),
                'tags': item.get('tags', []) or []
            })

        return result, total

    def search(self, query: str = None, type_filter: str = None,
               tag_filter: str = None, source_filter: str = None,
               page: int = 1, page_size: int = 50) -> Tuple[List[dict], int]:
        """搜索记忆"""
        candidates: Optional[Set[str]] = None

        if query:
            query_words = _tokenize(query)
            if query_words:
                first = True
                for w in query_words:
                    s = self._inverted_index.get(w)
                    if s is None:
                        return [], 0
                    if first:
                        candidates = set(s)  # 复制一份，避免污染原索引
                        first = False
                    else:
                        candidates &= s
                if not candidates:
                    return [], 0
            else:
                return [], 0

        if type_filter:
            type_ids = self._types.get(type_filter)
            if type_ids is not None:
                candidates = type_ids if candidates is None else candidates & type_ids
            else:
                return [], 0

        if tag_filter:
            tag_ids = self._tags.get(tag_filter)
            if tag_ids is not None:
                candidates = tag_ids if candidates is None else candidates & tag_ids
            else:
                return [], 0

        if source_filter:
            src_ids = self._sources.get(source_filter)
            if src_ids is not None:
                candidates = src_ids if candidates is None else candidates & src_ids
            else:
                return [], 0

        # 获取排序后的 id
        sorted_ids = self._get_sorted_ids(candidates)

        total = len(sorted_ids)
        start = (page - 1) * page_size
        end = start + page_size
        page_ids = sorted_ids[start:end]

        # 构建结果 - 用局部变量加速
        memories = self._memories
        result = []
        for mid in page_ids:
            item = memories[mid]
            content = item.get('content')
            if isinstance(content, dict):
                desc = content.get('description', '') or ''
            elif isinstance(content, str):
                desc = content
            else:
                desc = item.get('description', '') or ''

            result.append({
                'id': item.get('id', mid),
                'type': item.get('type', ''),
                'description': desc,
                'timestamp': item.get('timestamp', ''),
                'source': item.get('source', SOURCE_PERSONAL),
                'tags': item.get('tags', []) or []
            })

        return result, total
    
    def get_all_types(self) -> List[str]:
        return sorted(self._types.keys())
    
    def get_all_tags(self) -> List[str]:
        return sorted(self._tags.keys())
    
    def get_all_sources(self) -> List[str]:
        return sorted(self._sources.keys())
    
    def get_source_stats(self) -> Dict[str, int]:
        return {s: len(ids) for s, ids in self._sources.items()}
    
    def get_memory_detail(self, memory_id: str) -> Optional[dict]:
        """获取完整记忆详情（用于编辑显示）"""
        item = self._memories.get(memory_id)
        if item is None:
            return None
        content = item.get('content', {})
        desc = content.get('description', '') if isinstance(content, dict) else str(content)
        structured = content.get('structured', {}) if isinstance(content, dict) else {}
        return {
            'id': item.get('id', memory_id),
            'type': item.get('type', ''),
            'description': desc,
            'structured': structured,
            'timestamp': item.get('timestamp', ''),
            'source': item.get('source', SOURCE_PERSONAL),
            'tags': item.get('tags', []) or [],
            'links': item.get('links', []) or []
        }
    
    # ==================== 其他接口（保持兼容）====================
    
    def cleanup_dead_links(self) -> int:
        cleaned = 0
        valid_ids = set(self._memories.keys())
        
        for item in self._memories.values():
            links = item.get('links', [])
            if links:
                new_links = [lid for lid in links if lid in valid_ids]
                if len(new_links) != len(links):
                    item['links'] = new_links
                    cleaned += len(links) - len(new_links)
                    self._dirty = True
        self._sorted_ids_cache = None
        
        return cleaned
    
    def decide(self, state: dict) -> Tuple[str, str]:
        """决策接口，返回 (推荐动作字符串, 决策id)"""
        from decision_engine import match_derived_rules

        state = state if isinstance(state, dict) else {}
        matches = match_derived_rules(self, state)
        decision_id = str(uuid.uuid4())

        if matches:
            best = matches[0]
            return best['action'], decision_id
        return '无匹配规则', decision_id
    
    def feedback(self, decision_id: str, action: str, state: dict, result: str, score: str = None) -> str:
        """结果反馈，生成 personal 记忆"""
        desc = f"决策：{action}，状态：{json.dumps(state, ensure_ascii=False)}，结果：{result}"
        if score:
            desc += f"，评分：{score}"
        
        tags = ['决策', action, result]
        if score:
            tags.append(f'评分{score}')
        
        structured = {
            'decision_id': decision_id,
            'action': action,
            'state': state,
            'result': result,
            'score': score
        }
        
        return self.create_memory(
            description=desc,
            type_='决策记录',
            source=SOURCE_PERSONAL,
            tags=tags,
            structured=structured
        )
    
    def trigger_rule_induction(self) -> int:
        """规则归纳 - 从决策记录中提取规则"""
        decisions = [item for item in self._memories.values()
                    if item.get('source') == SOURCE_PERSONAL and item.get('type') == '决策记录']
        
        if len(decisions) < 5:
            return 0
        
        from decision_engine import state_cluster_key

        # 按状态聚类（通用：排序后的键值对签名）
        clusters: Dict[str, List[dict]] = {}
        for d in decisions:
            content = d.get('content', {})
            structured = content.get('structured', {}) if isinstance(content, dict) else {}
            state = structured.get('state', {})
            key = state_cluster_key(state if isinstance(state, dict) else {})
            if key not in clusters:
                clusters[key] = []
            clusters[key].append(d)
        
        new_rules = 0
        for key, cluster_items in clusters.items():
            if len(cluster_items) < 5:
                continue
            
            # 统计各动作的胜率
            action_stats: Dict[str, Dict[str, int]] = {}
            for d in cluster_items:
                content = d.get('content', {})
                structured = content.get('structured', {}) if isinstance(content, dict) else {}
                action = str(structured.get('action', 'unknown'))
                result = str(structured.get('result', 'unknown'))
                
                if action not in action_stats:
                    action_stats[action] = {'win': 0, 'total': 0}
                action_stats[action]['total'] += 1
                if result == 'win':
                    action_stats[action]['win'] += 1
            
            for action, stats in action_stats.items():
                total = stats['total']
                win = stats['win']
                win_rate = win / total if total > 0 else 0
                
                if win_rate >= 0.7 and total >= 5:
                    # 检查是否已存在
                    exists = False
                    for rule in self._memories.values():
                        if rule.get('source') == SOURCE_DERIVED_RULE:
                            rcontent = rule.get('content', {})
                            rstruct = rcontent.get('structured', {}) if isinstance(rcontent, dict) else {}
                            if rstruct.get('conditions', {}).get('cluster') == key and rstruct.get('recommended_action') == action:
                                exists = True
                                break
                    
                    if not exists:
                        desc = f"IF {key} THEN 推荐 {action} (置信度 {win_rate*100:.0f}%, 基于 {total} 条样本)"
                        self.create_memory(
                            description=desc,
                            type_='决策规则',
                            source=SOURCE_DERIVED_RULE,
                            tags=['规则', action],
                            structured={'conditions': {'cluster': key}, 'recommended_action': action,
                                       'confidence': win_rate, 'sample_count': total}
                        )
                        new_rules += 1
        
        return new_rules
    
    def check_similarity(self, description: str, threshold: float = 0.9) -> List[Tuple[str, float]]:
        """检查相似度，返回 [(id, score), ...]"""
        similar = []
        words_new = _tokenize(description)
        
        if not words_new:
            return similar
        
        # 只检查 personal 记录
        personal_ids = self._sources.get(SOURCE_PERSONAL, set())
        
        for mid in personal_ids:
            item = self._memories.get(mid)
            if item is None:
                continue
            content = item.get('content', {})
            desc = content.get('description', '') if isinstance(content, dict) else str(content)
            words_exist = _tokenize(desc)
            
            if not words_exist:
                continue
            intersection = len(words_new & words_exist)
            union = len(words_new | words_exist)
            similarity = intersection / union if union > 0 else 0
            
            if similarity >= threshold:
                similar.append((mid, similarity))
        
        return sorted(similar, key=lambda x: -x[1])[:10]
    
    # ==================== 属性 ====================
    
    @property
    def total_count(self) -> int:
        return len(self._memories)
    
    @property
    def is_dirty(self) -> bool:
        return self._dirty
    
    def set_save_callback(self, callback: Callable):
        self._save_callback = callback
