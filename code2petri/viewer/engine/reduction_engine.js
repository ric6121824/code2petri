/**
 * Live Fold Reduction Engine for code2petri.
 * Implements client-side Petri net reductions and SESE macro folds.
 */

(function(root, factory) {
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = factory();
  } else {
    const exports = factory();
    if (typeof window !== 'undefined') {
      Object.assign(window, exports);
    } else if (typeof globalThis !== 'undefined') {
      Object.assign(globalThis, exports);
    }
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this), function() {
      class SESEInfrastructure {
        constructor(cy) {
          this.cy = cy;
          this._activeAdjacency = null;
        }

        _buildAdjacencyIndex(ignoreExceptionAlternatives = false) {
          const outgoing = new Map();
          const incoming = new Map();
          const isAlternative = function(node) {
            if (!node || !node.hasClass || !node.hasClass('transition')) return false;
            const metadata = node.data('metadata') || {};
            return node.data('exception_alternative') === true || metadata.exception_alternative === true;
          };
          this.cy.edges().forEach(function(edge) {
            const sourceId = edge.source().id();
            const targetId = edge.target().id();
            // Validate normal structure on its own; the outcome interface is checked
            // separately before offering an exception-aware fold.
            if (ignoreExceptionAlternatives && (isAlternative(edge.source()) || isAlternative(edge.target()))) return;
            if (!outgoing.has(sourceId)) outgoing.set(sourceId, []);
            if (!incoming.has(targetId)) incoming.set(targetId, []);
            outgoing.get(sourceId).push(targetId);
            incoming.get(targetId).push(sourceId);
          });
          return { outgoing: outgoing, incoming: incoming };
        }

        _reachability(startNodeId, boundaryNodeId, getNeighbors, allowedNodeIds = null, traverseBoundary = false) {
          const queue = [startNodeId];
          const nodes = new Set([startNodeId]);
          if (!traverseBoundary && boundaryNodeId !== null && boundaryNodeId !== undefined) {
            nodes.add(boundaryNodeId);
          }
          while (queue.length > 0) {
            const currId = queue.shift();
            if (!traverseBoundary && currId === boundaryNodeId) continue;
            const neighbors = getNeighbors(currId);
            for (let i = 0; i < neighbors.length; i++) {
              const neighborId = neighbors[i];
              if (allowedNodeIds && !allowedNodeIds.has(neighborId)) continue;
              if (!nodes.has(neighborId)) {
                nodes.add(neighborId);
                queue.push(neighborId);
              }
            }
          }
          return nodes;
        }

        _forwardNeighbors(currId) {
          if (this._activeAdjacency) return this._activeAdjacency.outgoing.get(currId) || [];
          const node = this.cy.getElementById(currId);
          if (!node || node.length === 0) return [];
          return node.outgoers('edge').map(function(edge) {
            return edge.target().id();
          });
        }

        _backwardNeighbors(currId) {
          if (this._activeAdjacency) return this._activeAdjacency.incoming.get(currId) || [];
          const node = this.cy.getElementById(currId);
          if (!node || node.length === 0) return [];
          return node.incomers('edge').map(function(edge) {
            return edge.source().id();
          });
        }

        forwardReachability(sourceId, sinkId) {
          const self = this;
          return this._reachability(sourceId, sinkId, function(currId) {
            return self._forwardNeighbors(currId);
          });
        }

        backwardReachability(sinkId, sourceId) {
          const self = this;
          return this._reachability(sinkId, sourceId, function(currId) {
            return self._backwardNeighbors(currId);
          });
        }

        isReachable(sourceId, sinkId) {
          if (sourceId === sinkId) return true;
          const self = this;
          return this._reachability(sourceId, null, function(currId) {
            return self._forwardNeighbors(currId);
          }).has(sinkId);
        }

        _matchingSESEReachability(forward, backward, minTransitions) {
          if (forward.size !== backward.size) return null;
          for (const nodeId of forward) {
            if (!backward.has(nodeId)) return null;
          }

          let transitionCount = 0;
          for (const nodeId of forward) {
            const node = this.cy.getElementById(nodeId);
            if (node && node.length > 0 && node.hasClass('transition')) transitionCount++;
          }
          return transitionCount >= minTransitions ? forward : null;
        }

        findSESENodes(sourceId, sinkId, minTransitions = 2) {
          if (sourceId === sinkId) return null;
          const srcNode = this.cy.getElementById(sourceId);
          const snkNode = this.cy.getElementById(sinkId);
          if (!srcNode || srcNode.length === 0 || !snkNode || snkNode.length === 0) {
            return null;
          }

          if (!this.isReachable(sourceId, sinkId)) {
            return null;
          }

          const fwd = this.forwardReachability(sourceId, sinkId);
          const bwd = this.backwardReachability(sinkId, sourceId);
          return this._matchingSESEReachability(fwd, bwd, minTransitions);
        }

        findScopedSESENodes(sourceId, sinkId, allowedNodeIds, minTransitions = 2) {
          if (sourceId === sinkId || !allowedNodeIds ||
              !allowedNodeIds.has(sourceId) || !allowedNodeIds.has(sinkId)) {
            return null;
          }
          const srcNode = this.cy.getElementById(sourceId);
          const snkNode = this.cy.getElementById(sinkId);
          if (!srcNode || srcNode.length === 0 || !snkNode || snkNode.length === 0) return null;

          const forward = this._reachability(
            sourceId,
            sinkId,
            this._forwardNeighbors.bind(this),
            allowedNodeIds
          );
          if (!forward.has(sinkId)) return null;

          // Within a selected function, reverse reachability may pass through its
          // entrance place to include a loop that returns to the shared boundary.
          // The allowed-node set keeps this traversal out of caller transitions.
          const backward = this._reachability(
            sinkId,
            sourceId,
            this._backwardNeighbors.bind(this),
            allowedNodeIds,
            true
          );
          return this._matchingSESEReachability(forward, backward, minTransitions);
        }

        calculateSymmetryMultiplier(componentNodeIds, targetNodeIds = null, useSubnetDegrees = true) {
          const compSet = new Set(componentNodeIds);
          const targetSet = targetNodeIds ? new Set(targetNodeIds) : compSet;

          let splits = 0;
          let joins = 0;

          if (useSubnetDegrees) {
            const subnetOut = new Map();
            const subnetIn = new Map();

            compSet.forEach(function(sourceId) {
              const srcNode = this.cy.getElementById(sourceId);
              if (srcNode && srcNode.length > 0) {
                srcNode.outgoers('edge').forEach(function(edge) {
                  const tgtId = edge.target().id();
                  if (compSet.has(tgtId)) {
                    subnetOut.set(sourceId, (subnetOut.get(sourceId) || 0) + 1);
                    subnetIn.set(tgtId, (subnetIn.get(tgtId) || 0) + 1);
                  }
                });
              }
            }, this);

            targetSet.forEach(function(nid) {
              if ((subnetOut.get(nid) || 0) > 1) splits++;
              if ((subnetIn.get(nid) || 0) > 1) joins++;
            });
          } else {
            targetSet.forEach(function(nid) {
              const node = this.cy.getElementById(nid);
              if (node && node.length > 0) {
                if (node.outgoers('edge').length > 1) splits++;
                if (node.incomers('edge').length > 1) joins++;
              }
            }, this);
          }

          return Math.abs(splits - joins) + 1;
        }

        calculateSubnetSymmetry(componentNodeIds, useSubnetDegrees = true) {
          const compSet = new Set(componentNodeIds);
          const placeIds = [];
          const transIds = [];

          compSet.forEach(function(nid) {
            const node = this.cy.getElementById(nid);
            if (node && node.length > 0) {
              if (node.hasClass('place')) {
                placeIds.push(nid);
              } else if (node.hasClass('transition')) {
                transIds.push(nid);
              }
            }
          }, this);

          const diffP = this.calculateSymmetryMultiplier(compSet, placeIds, useSubnetDegrees);
          const diffT = this.calculateSymmetryMultiplier(compSet, transIds, useSubnetDegrees);

          return { diffP: diffP, diffT: diffT };
        }

        _findAllCandidates(candidates, findNodes, ignoreExceptionAlternatives = false) {
          candidates = Array.from(candidates || []).sort();
          const results = [];
          const previousAdjacency = this._activeAdjacency;
          this._activeAdjacency = this._buildAdjacencyIndex(ignoreExceptionAlternatives);
          try {
            for (let i = 0; i < candidates.length; i++) {
              for (let j = 0; j < candidates.length; j++) {
                if (i === j) continue;
                const sourceId = candidates[i];
                const sinkId = candidates[j];
                const nodes = findNodes(sourceId, sinkId);
                if (nodes) {
                  results.push({
                    sourceId: sourceId,
                    sinkId: sinkId,
                    nodes: nodes
                  });
                }
              }
            }
          } finally {
            this._activeAdjacency = previousAdjacency;
          }
          return results;
        }

        findAllSESECandidates(boundaryIds = null, minTransitions = 2, ignoreExceptionAlternatives = false) {
          const candidates = boundaryIds
            ? Array.from(boundaryIds)
            : this.cy.nodes('.place').map(function(n) { return n.id(); });
          return this._findAllCandidates(candidates, (sourceId, sinkId) => {
            return this.findSESENodes(sourceId, sinkId, minTransitions);
          }, ignoreExceptionAlternatives);
        }

        findAllScopedSESECandidates(boundaryIds, allowedNodeIds, minTransitions = 2, ignoreExceptionAlternatives = false) {
          const candidates = Array.from(boundaryIds || []).filter(function(nodeId) {
            return allowedNodeIds && allowedNodeIds.has(nodeId);
          });
          return this._findAllCandidates(candidates, (sourceId, sinkId) => {
            return this.findScopedSESENodes(sourceId, sinkId, allowedNodeIds, minTransitions);
          }, ignoreExceptionAlternatives);
        }
      }

      // Phase 2.7 Live Fold Reduction Engine
      class LiveFoldReductionEngine {
        constructor(cy, options = {}) {
          this.cy = cy;
          this.expandedNodes = options.expandedNodes || null;
          this.classifyEscapingExceptions = options.classifyEscapingExceptions || null;
          this.stepCounter = 0;
          this.history = [];
          this.cfg = {
            sequence: options.sequence !== undefined ? options.sequence : 0.0,
            choice: options.choice !== undefined ? options.choice : 1.0,
            loop: options.loop !== undefined ? options.loop : 3.0,
            marked_graph: options.marked_graph !== undefined ? options.marked_graph : 2.0,
            state_machine: options.state_machine !== undefined ? options.state_machine : 2.0,
            well_structured: options.well_structured !== undefined ? options.well_structured : 2.0,
            unstructured: options.unstructured !== undefined ? options.unstructured : 7.0
          };
          this.sese = new SESEInfrastructure(cy);
          this.rememberedCustomNames = new Map();
        }

        _getNodeAncestors(nodeId) {
          const ancestors = [];
          let curr = nodeId;
          const visited = new Set();
          while (curr && !visited.has(curr)) {
            visited.add(curr);
            ancestors.push(curr);
            const node = this.cy.getElementById(curr);
            if (!node || node.length === 0) break;
            curr = node.data('parent') || null;
          }
          return ancestors;
        }

        _findLowestCommonAncestor(parent1Id, parent2Id) {
          if (!parent1Id || !parent2Id) return null;
          if (parent1Id === parent2Id) return parent1Id;
          const ancestors1 = this._getNodeAncestors(parent1Id);
          const ancestors2 = new Set(this._getNodeAncestors(parent2Id));
          for (const anc of ancestors1) {
            if (ancestors2.has(anc)) {
              return anc;
            }
          }
          return null;
        }

        _findLowestCommonAncestorMultiple(parentIds) {
          if (!parentIds || !Array.isArray(parentIds)) return null;
          const valid = parentIds.filter(Boolean);
          if (valid.length === 0) return null;
          let lca = valid[0];
          for (let i = 1; i < valid.length; i++) {
            lca = this._findLowestCommonAncestor(lca, valid[i]);
            if (!lca) return null;
          }
          return lca;
        }


        _consumedSubnetKey(consumedSubnet) {
          if (!consumedSubnet) return null;
          if (consumedSubnet.consumedPlaceId) {
            const consumedPlaceKey = String(consumedSubnet.consumedPlaceId);
            return `place::${consumedPlaceKey}`;
          }
          if (consumedSubnet.componentType === 'Choice') {
            const consumedTransKey = Array.isArray(consumedSubnet.consumedTransIds)
              ? consumedSubnet.consumedTransIds.slice().sort().join('+')
              : '';
            const consumedPlaceKey = `${consumedSubnet.sourcePlaceId}::${consumedSubnet.targetPlaceId}`;
            return `choice::${consumedPlaceKey}::${consumedTransKey}`;
          }
          if (Array.isArray(consumedSubnet.consumedTransIds) && consumedSubnet.consumedTransIds.length > 0) {
            const consumedTransKey = consumedSubnet.consumedTransIds.slice().sort().join('+');
            return `${consumedSubnet.componentType || 'subnet'}::${consumedTransKey}`;
          }
          if (consumedSubnet.opaqueId) {
            return `opaque::${consumedSubnet.opaqueId}`;
          }
          return null;
        }

        static generateTauBadgeSvg(tau) {
          if (tau === undefined || tau === null) return '';
          const tauVal = Number(tau);
          const tauStr = Number.isInteger(tauVal) ? tauVal.toFixed(1) : String(tauVal);
          const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="18" viewBox="0 0 50 18">' +
            '<rect x="1" y="1" width="48" height="16" rx="8" fill="#24292e" stroke="#61afef" stroke-width="1.5"/>' +
            '<text x="25" y="12.5" font-family="ui-monospace, monospace" font-size="10" font-weight="bold" fill="#ffffff" text-anchor="middle">τ=' + tauStr + '</text>' +
            '</svg>';
          return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
        }

        _createOpaqueComponentNode(optionsOrId, ...legacyArgs) {
          let opts = {};
          if (typeof optionsOrId === 'object' && optionsOrId !== null) {
            opts = optionsOrId;
          } else {
            opts = {
              opaqueId: optionsOrId,
              label: legacyArgs[0],
              rawLabel: legacyArgs[1],
              tau: legacyArgs[2],
              omega: legacyArgs[3],
              componentType: legacyArgs[4],
              parentId: legacyArgs[5],
              consumedSubnet: legacyArgs[6],
              position: legacyArgs[7] || null
            };
          }
          const consumedSubnet = opts.consumedSubnet || {};
          const opaqueId = opts.opaqueId || consumedSubnet.opaqueId;
          const tau = opts.tau !== undefined ? opts.tau : consumedSubnet.tau;
          const omega = opts.omega !== undefined ? opts.omega : consumedSubnet.omega;
          const componentType = opts.componentType || consumedSubnet.componentType;
          const parentId = opts.parentId !== undefined ? opts.parentId : (consumedSubnet.parentCompound || null);
          const rawLabel = opts.rawLabel || opts.label || opaqueId;
          let label = opts.label || opaqueId;
          const position = opts.position || null;

          // Check if there is a remembered custom name from a previous rename
          let customName = opts.customName || null;
          if (!customName && consumedSubnet) {
            if (consumedSubnet.custom_name) {
              customName = consumedSubnet.custom_name;
            }
            if (!customName) {
              const subnetKey = this._consumedSubnetKey(consumedSubnet);
              if (subnetKey && this.rememberedCustomNames.has(subnetKey)) {
                customName = this.rememberedCustomNames.get(subnetKey);
              }
            }
          }
          if (!customName && this.rememberedCustomNames.has(opaqueId)) {
            customName = this.rememberedCustomNames.get(opaqueId);
          }

          if (customName) {
            label = customName;
          }

          let minLine = null;
          let maxLine = null;
          if (Array.isArray(consumedSubnet.nodes)) {
            consumedSubnet.nodes.forEach(function(n) {
              if (n && n.data) {
                const rawLine = n.data.source_line !== undefined && n.data.source_line !== null
                  ? n.data.source_line
                  : (n.data.line_number !== undefined && n.data.line_number !== null ? n.data.line_number : null);
                if (rawLine !== null && rawLine !== '') {
                  const line = Number(rawLine);
                  if (!isNaN(line) && line > 0) {
                    if (minLine === null || line < minLine) minLine = line;
                    if (maxLine === null || line > maxLine) maxLine = line;
                  }
                }
              }
            });
          }

          let sourceLine = null;
          if (minLine !== null) {
            sourceLine = minLine === maxLine ? String(minLine) : `${minLine}–${maxLine}`;
          }

          const newNodeData = {
            id: opaqueId,
            label: label,
            raw_label: customName || rawLabel,
            type: 'Opaque Transition',
            component_type: componentType,
            is_opaque: true,
            opaque: true,
            step_number: this.stepCounter,
            tau: tau,
            omega: omega,
            source_line: sourceLine,
            line_number: minLine !== null ? String(minLine) : null,
            badge_svg: LiveFoldReductionEngine.generateTauBadgeSvg(tau),
            consumedSubnet: consumedSubnet,
            consumedSubgraph: consumedSubnet
          };
          if (customName) {
            newNodeData.custom_name = customName;
          }
          if (parentId) {
            newNodeData.parent = parentId;
          }

          const nodeDef = {
            group: 'nodes',
            data: newNodeData,
            classes: 'transition opaque component'
          };
          if (position) {
            nodeDef.position = Object.assign({}, position);
          }

          const addedNode = this.cy.add(nodeDef);
          this._updateCollapsedCompoundStates();
          return addedNode;
        }

        calculateSMScore() {
          let sm = 0.0;
          this.cy.nodes('.transition').forEach(function(t) {
            const tau = parseFloat(t.data('tau'));
            sm += isNaN(tau) ? 1.0 : tau;
          });
          return parseFloat(sm.toFixed(2));
        }

        isCollapsedCompound(node) {
          if (!node || typeof node.hasClass !== 'function') return false;
          return node.hasClass('collapsed-compound') ||
            node.data('is_collapsed_compound') === true ||
            Boolean(node.data('collapsed_opaque_id'));
        }

        isOpaqueTransition(node) {
          if (!node || typeof node.hasClass !== 'function') return false;
          return node.data('is_opaque') === true ||
            node.data('opaque') === true ||
            node.hasClass('component') ||
            node.hasClass('opaque');
        }

        isCollapsedChild(node) {
          if (!node || typeof node.hasClass !== 'function') return false;
          return node.hasClass('collapsed-child') || node.data('is_collapsed_child') === true;
        }

        _getCompoundFunctionName(compoundNode) {
          if (!compoundNode) return '';
          let fnName = compoundNode.data('function_name');
          if (!fnName) {
            fnName = compoundNode.data('label') || compoundNode.id();
          }
          fnName = String(fnName).replace(/\(\)$/, '').trim();
          if (fnName.startsWith('compound_')) {
            fnName = fnName.replace(/^compound_/, '');
          }
          return fnName;
        }

        _updateCollapsedCompoundStates(specificParentId = null) {
          const self = this;
          let targetCompounds;
          if (specificParentId) {
            const specificNode = this.cy.getElementById(specificParentId);
            targetCompounds = (specificNode && specificNode.length > 0) ? specificNode : this.cy.collection();
          } else {
            targetCompounds = this.cy.nodes('.compound');
          }

          targetCompounds.forEach(function(compoundNode) {
            const cId = compoundNode.id();
            const children = self.cy.nodes().filter(function(n) {
              return n.data('parent') === cId && n.inside();
            });

            if (children.length === 1) {
              const onlyChild = children[0];
              if (self.isOpaqueTransition(onlyChild)) {
                // Transition to Collapsed Compound State automatically
                compoundNode.addClass('collapsed-compound');
                const opaqueId = onlyChild.id();
                const fnName = self._getCompoundFunctionName(compoundNode);

                if (!compoundNode.data('original_label')) {
                  compoundNode.data('original_label', compoundNode.data('label') || compoundNode.id());
                }

                const compoundCustom = compoundNode.data('custom_name');
                const childCustom = onlyChild.data('custom_name') || (self.rememberedCustomNames && self.rememberedCustomNames.get(opaqueId));
                const labelSuffix = childCustom || opaqueId;
                const collapsedLabel = compoundCustom || `${fnName} (${labelSuffix})`;
                compoundNode.data('collapsed_label', collapsedLabel);
                compoundNode.data('label', collapsedLabel);
                compoundNode.data('collapsed_opaque_id', opaqueId);
                compoundNode.data('is_collapsed_compound', true);

                // Hide internal child node
                onlyChild.addClass('collapsed-child');
                onlyChild.data('is_collapsed_child', true);
                if (!onlyChild.data('original_label')) {
                  onlyChild.data('original_label', onlyChild.data('label') || onlyChild.id());
                }
                onlyChild.data('label', '');
                return;
              }
            }

            // If not meeting criteria and was collapsed, uncollapse (e.g. after unfold or reset)
            if (self.isCollapsedCompound(compoundNode)) {
              compoundNode.removeClass('collapsed-compound');
              compoundNode.removeData('collapsed_opaque_id');
              compoundNode.removeData('is_collapsed_compound');
              compoundNode.removeData('collapsed_label');
              if (compoundNode.data('original_label')) {
                compoundNode.data('label', compoundNode.data('original_label'));
                compoundNode.removeData('original_label');
              } else {
                const origFn = compoundNode.data('function_name');
                if (origFn) {
                  compoundNode.data('label', origFn.endsWith('()') ? origFn : (origFn + '()'));
                }
              }
            }

            // Restore any children that might have collapsed-child class if > 1 children
            if (children.length > 1) {
              children.forEach(function(child) {
                if (self.isCollapsedChild(child)) {
                  child.removeClass('collapsed-child');
                  child.removeData('is_collapsed_child');
                  if (child.data('original_label')) {
                    child.data('label', child.data('original_label'));
                    child.removeData('original_label');
                  }
                }
              });
            }
          });
        }

        renameNode(nodeOrId, newName) {
          const node = typeof nodeOrId === 'string' ? this.cy.getElementById(nodeOrId) : nodeOrId;
          if (!node || node.length === 0) return false;
          const trimmed = (newName || '').trim();
          if (!trimmed) return false;

          node.data('label', trimmed);
          node.data('raw_label', trimmed);
          node.data('custom_name', trimmed);

          // If node itself is a collapsed compound, also update collapsed_label and internal opaque child
          if (this.isCollapsedCompound(node)) {
            node.data('collapsed_label', trimmed);
            const childId = node.data('collapsed_opaque_id');
            if (childId) {
              const childNode = this.cy.getElementById(childId);
              if (childNode && childNode.length > 0) {
                childNode.data('custom_name', trimmed);
                childNode.data('raw_label', trimmed);
                this._rememberCustomName(childNode, trimmed);
              }
            }
          }

          // Remember custom name in engine registry and on consumed elements
          this._rememberCustomName(node, trimmed);

          // If inside a collapsed compound, update its banner
          const parentId = node.data('parent');
          if (parentId) {
            const parentNode = this.cy.getElementById(parentId);
            if (parentNode && parentNode.length > 0 && this.isCollapsedCompound(parentNode)) {
              const fnName = this._getCompoundFunctionName(parentNode);
              const newCollapsedLabel = `${fnName} (${trimmed})`;
              parentNode.data('collapsed_label', newCollapsedLabel);
              parentNode.data('label', newCollapsedLabel);
            }
          }
          return true;
        }

        _rememberCustomName(node, customName) {
          if (!node || !customName) return;
          const nodeId = typeof node.id === 'function' ? node.id() : String(node);
          this.rememberedCustomNames.set(nodeId, customName);

          const consumedSubnet = typeof node.data === 'function' ? (node.data('consumedSubnet') || node.data('consumedSubgraph')) : null;
          if (consumedSubnet) {
            consumedSubnet.custom_name = customName;
            const subnetKey = this._consumedSubnetKey(consumedSubnet);
            if (subnetKey) {
              this.rememberedCustomNames.set(subnetKey, customName);
            }
          }
        }

        isFunctionFoldedIntoSingleComponent(compoundIdOrNode) {
          if (!compoundIdOrNode) return false;
          const compoundId = typeof compoundIdOrNode === 'string'
            ? compoundIdOrNode
            : (compoundIdOrNode.id ? compoundIdOrNode.id() : null);
          if (!compoundId) return false;
          const compoundNode = this.cy.getElementById(compoundId);
          if (!compoundNode || compoundNode.length === 0) return false;

          if (this.isCollapsedCompound(compoundNode)) {
            return true;
          }

          const self = this;
          const children = this.cy.nodes().filter(function(n) {
            return n.data('parent') === compoundId;
          });
          if (children.length === 1) {
            const child = children[0];
            if (self.isOpaqueTransition(child)) {
              return true;
            }
          }

          return false;
        }

        _ordinarySingletonTransition(compoundIdOrNode) {
          const compoundId = typeof compoundIdOrNode === 'string'
            ? compoundIdOrNode
            : (compoundIdOrNode && typeof compoundIdOrNode.id === 'function' ? compoundIdOrNode.id() : null);
          if (!compoundId) return null;
          const compoundNode = this.cy.getElementById(compoundId);
          if (!compoundNode || compoundNode.length === 0 || !compoundNode.hasClass('compound')) return null;
          const children = this.cy.nodes().filter(function(node) {
            return node.data('parent') === compoundId && node.inside();
          });
          if (children.length !== 1 || !children[0].hasClass('transition') || this.isOpaqueTransition(children[0])) return null;
          return children[0];
        }

        _isFunctionAtomicForBoundary(compoundIdOrNode) {
          return this.isFunctionFoldedIntoSingleComponent(compoundIdOrNode) ||
            Boolean(this._ordinarySingletonTransition(compoundIdOrNode));
        }

        _allocateComponentId() {
          let stepNumber = this.stepCounter;
          let componentId;
          do {
            stepNumber++;
            componentId = 'c_' + String(stepNumber).padStart(2, '0');
          } while (this.cy.getElementById(componentId).length > 0);
          this.stepCounter = stepNumber;
          return { stepNumber: stepNumber, componentId: componentId };
        }

        _completeOrdinarySingletonFunction(compoundIdOrNode) {
          const compoundId = typeof compoundIdOrNode === 'string'
            ? compoundIdOrNode
            : (compoundIdOrNode && typeof compoundIdOrNode.id === 'function' ? compoundIdOrNode.id() : null);
          const child = this._ordinarySingletonTransition(compoundId);
          if (!child) return null;

          const inEdges = child.incomers('edge');
          const outEdges = child.outgoers('edge');
          if (inEdges.length !== 1 || outEdges.length !== 1 ||
              !inEdges[0].source().hasClass('place') || !outEdges[0].target().hasClass('place')) return null;

          const allocation = this._allocateComponentId();
          const opaqueId = allocation.componentId;
          const originalNode = {
            group: 'nodes',
            data: Object.assign({}, child.data()),
            classes: child.classes().join(' '),
            position: Object.assign({}, child.position())
          };
          const copyArc = function(edge, direction) {
            return {
              edgeId: edge.id(),
              sourceId: edge.source().id(),
              targetId: edge.target().id(),
              originalSourceId: direction === 'out' ? child.id() : undefined,
              originalTargetId: direction === 'in' ? child.id() : undefined,
              data: Object.assign({}, edge.data()),
              weight: edge.data('weight') === undefined ? 1 : edge.data('weight'),
              classes: edge.classes().join(' ')
            };
          };
          const boundaryInArcs = inEdges.map(function(edge) {
            const arc = copyArc(edge, 'in');
            arc.targetId = opaqueId;
            return arc;
          });
          const boundaryOutArcs = outEdges.map(function(edge) {
            const arc = copyArc(edge, 'out');
            arc.sourceId = opaqueId;
            return arc;
          });
          const tauValue = child.data('tau') === undefined || child.data('tau') === null
            ? 1.0
            : parseFloat(child.data('tau'));
          const tau = isNaN(tauValue) ? 1.0 : tauValue;
          const consumedSubnet = {
            stepNumber: allocation.stepNumber,
            opaqueId: opaqueId,
            componentType: 'Function',
            omega: 0,
            tau: tau,
            parentCompound: compoundId,
            consumedTransIds: [child.id()],
            nodes: [originalNode],
            internalEdges: [],
            consumedCompounds: [],
            boundaryInArcs: boundaryInArcs,
            boundaryOutArcs: boundaryOutArcs,
            atomicFunctionCompletion: true
          };

          inEdges.concat(outEdges).forEach(edge => this.cy.remove(edge));
          this.cy.remove(child);
          const opaqueNode = this._createOpaqueComponentNode({
            opaqueId: opaqueId,
            label: opaqueId,
            rawLabel: child.data('raw_label') || child.data('label') || child.id(),
            tau: tau,
            omega: 0,
            componentType: 'Function',
            parentId: compoundId,
            consumedSubnet: consumedSubnet,
            position: originalNode.position
          });
          const self = this;
          boundaryInArcs.concat(boundaryOutArcs).forEach(function(arc, index) {
            const baseId = `arc_atomic_${opaqueId}_${index}`;
            let edgeId = baseId;
            let suffix = 0;
            while (self.cy.getElementById(edgeId).length > 0) edgeId = `${baseId}_${++suffix}`;
            const edgeData = Object.assign({}, arc.data || {}, {
              id: edgeId,
              source: arc.sourceId,
              target: arc.targetId,
              weight: arc.weight
            });
            self.cy.add({
              group: 'edges',
              data: edgeData,
              classes: arc.classes || 'arc'
            });
          });
          this._updateCollapsedCompoundStates();
          return { opaqueId: opaqueId, stepNumber: allocation.stepNumber, node: opaqueNode, consumedSubnet: consumedSubnet };
        }

        _findInternalOpaqueChild(compoundId) {
          const self = this;
          const directOpaqueChildren = this.cy.nodes().filter(function(n) {
            return n.data('parent') === compoundId && self.isOpaqueTransition(n);
          });
          return directOpaqueChildren.length > 0 ? directOpaqueChildren[0] : null;
        }

        _reinjectBoundaryArc(sourceId, targetId, bArc, idx) {
          const src = this.cy.getElementById(sourceId);
          const tgt = this.cy.getElementById(targetId);
          if (src.length === 0 || tgt.length === 0) return;

          const baseEdgeId = bArc.edgeId || bArc.id || `arc_restore_${sourceId}_${targetId}_${idx}`;
          let edgeId = baseEdgeId;
          let counter = 0;
          while (this.cy.getElementById(edgeId).length > 0) {
            edgeId = `${baseEdgeId}_${++counter}`;
          }

          const edgeData = Object.assign({}, bArc.data || {}, {
            id: edgeId,
            source: sourceId,
            target: targetId,
            weight: bArc.weight === undefined ? 1 : bArc.weight
          });
          this.cy.add({
            group: 'edges',
            data: edgeData,
            classes: bArc.classes || 'arc'
          });
        }

        _prepareOutcomeUnfoldPlan(opaqueNode, consumedSubnet, restore, summaries, internalEdges) {
          const compoundRecords = consumedSubnet.consumedCompounds === undefined
            ? [] : consumedSubnet.consumedCompounds;
          const nodeRecords = consumedSubnet.nodes;
          const restoredNodes = new Map();
          const compoundById = new Map();
          const restoredEdgeIds = new Set();
          const boundaryArcIds = new Set();
          const removedNodeIds = new Set([opaqueNode.id(), ...summaries.map(item => item.summaryId)]);
          const currentNodes = new Map();
          this.cy.nodes().forEach(node => {
            if (!removedNodeIds.has(node.id())) currentNodes.set(node.id(), node);
          });

          const isCompound = record => {
            const data = record && typeof record.data === 'function' ? record.data() : record && record.data;
            const classes = record && typeof record.classes === 'function'
              ? record.classes().join(' ')
              : record && record.classes;
            return Boolean(data && (data.is_compound === true || data.type === 'Compound Function Container')) ||
              (typeof classes === 'string' && classes.split(/\s+/).includes('compound'));
          };
          const validNodeRecord = (record, requireCompound) => {
            if (!record || record.group !== 'nodes' || !record.data ||
                typeof record.data !== 'object' || Array.isArray(record.data) ||
                typeof record.data.id !== 'string' || !record.data.id ||
                (record.data.parent !== undefined && record.data.parent !== null &&
                  (typeof record.data.parent !== 'string' || !record.data.parent)) ||
                (record.position !== undefined && (!record.position ||
                  !Number.isFinite(Number(record.position.x)) || !Number.isFinite(Number(record.position.y))))) {
              return false;
            }
            if (requireCompound && !isCompound(record)) return false;
            return true;
          };

          if (!Array.isArray(compoundRecords) || !Array.isArray(nodeRecords)) return null;
          for (const compound of compoundRecords) {
            if (!validNodeRecord(compound, true) || restoredNodes.has(compound.data.id) ||
                this.cy.getElementById(compound.data.id).length) return null;
            restoredNodes.set(compound.data.id, compound);
            compoundById.set(compound.data.id, compound);
          }
          for (const node of nodeRecords) {
            if (!validNodeRecord(node, false) || restoredNodes.has(node.data.id) ||
                this.cy.getElementById(node.data.id).length) return null;
            restoredNodes.set(node.data.id, node);
          }

          const getData = node => node && typeof node.data === 'function' ? node.data() : node && node.data;
          const parentChainIsValid = (nodeId, parentId) => {
            const seen = new Set([nodeId]);
            let currentId = parentId;
            while (currentId) {
              if (typeof currentId !== 'string' || seen.has(currentId)) return false;
              seen.add(currentId);
              const parent = restoredNodes.get(currentId) || currentNodes.get(currentId);
              if (!parent || !isCompound(parent)) return false;
              const parentData = getData(parent);
              currentId = parentData.parent || null;
            }
            return true;
          };
          for (const [nodeId, node] of restoredNodes) {
            const data = getData(node);
            if (data.parent && !parentChainIsValid(nodeId, data.parent)) return null;
          }

          const orderedCompounds = [];
          const insertedCompoundIds = new Set();
          const pendingCompounds = compoundRecords.slice();
          while (pendingCompounds.length) {
            const readyIndex = pendingCompounds.findIndex(compound => {
              const parentId = compound.data.parent;
              return !parentId || !compoundById.has(parentId) || insertedCompoundIds.has(parentId);
            });
            if (readyIndex < 0) return null;
            const [compound] = pendingCompounds.splice(readyIndex, 1);
            orderedCompounds.push(compound);
            insertedCompoundIds.add(compound.data.id);
          }

          const availableNodeIds = new Set([...currentNodes.keys(), ...restoredNodes.keys()]);
          const validateEdges = records => {
            if (!Array.isArray(records)) return false;
            for (const edge of records) {
              if (!edge || edge.group !== 'edges' || !edge.data ||
                  typeof edge.data !== 'object' || Array.isArray(edge.data) ||
                  typeof edge.data.id !== 'string' || !edge.data.id ||
                  typeof edge.data.source !== 'string' || !edge.data.source ||
                  typeof edge.data.target !== 'string' || !edge.data.target ||
                  this.cy.getElementById(edge.data.id).length || restoredEdgeIds.has(edge.data.id) ||
                  !availableNodeIds.has(edge.data.source) || !availableNodeIds.has(edge.data.target)) {
                return false;
              }
              restoredEdgeIds.add(edge.data.id);
            }
            return true;
          };
          if (!validateEdges(internalEdges) || !validateEdges(restore.edges)) return null;

          const boundaryInArcs = consumedSubnet.boundaryInArcs === undefined ? [] : consumedSubnet.boundaryInArcs;
          const boundaryOutArcs = consumedSubnet.boundaryOutArcs === undefined ? [] : consumedSubnet.boundaryOutArcs;
          if (!Array.isArray(boundaryInArcs) || !Array.isArray(boundaryOutArcs)) return null;
          const prepareBoundaryArcs = (records, isInput) => {
            const planned = [];
            for (const arc of records) {
              if (!arc || typeof arc !== 'object' || Array.isArray(arc) ||
                  typeof arc.sourceId !== 'string' || !arc.sourceId ||
                  typeof arc.targetId !== 'string' || !arc.targetId ||
                  (arc.edgeId !== undefined && (typeof arc.edgeId !== 'string' || !arc.edgeId)) ||
                  (arc.id !== undefined && (typeof arc.id !== 'string' || !arc.id)) ||
                  (arc.weight !== undefined && !Number.isFinite(Number(arc.weight))) ||
                  (arc.classes !== undefined && typeof arc.classes !== 'string' && !Array.isArray(arc.classes))) {
                return null;
              }
              if (['originalSourceId', 'originalTargetId'].some(key => arc[key] !== undefined &&
                  arc[key] !== null && (typeof arc[key] !== 'string' || !arc[key]))) return null;
              const sourceId = isInput
                ? arc.sourceId
                : (arc.originalSourceId || (arc.sourceId !== opaqueNode.id() ? arc.sourceId : null));
              const targetId = isInput
                ? (arc.originalTargetId || (arc.targetId !== opaqueNode.id() ? arc.targetId : null))
                : arc.targetId;
              if (!sourceId || !targetId) continue;
              if (!availableNodeIds.has(sourceId) || !availableNodeIds.has(targetId)) return null;
              const edgeId = arc.edgeId || arc.id;
              if (edgeId) {
                if (this.cy.getElementById(edgeId).length || restoredEdgeIds.has(edgeId) || boundaryArcIds.has(edgeId)) return null;
                boundaryArcIds.add(edgeId);
              }
              planned.push({ sourceId, targetId, arc });
            }
            return planned;
          };
          const plannedBoundaryInArcs = prepareBoundaryArcs(boundaryInArcs, true);
          const plannedBoundaryOutArcs = prepareBoundaryArcs(boundaryOutArcs, false);
          if (!plannedBoundaryInArcs || !plannedBoundaryOutArcs) return null;

          return {
            compounds: orderedCompounds,
            nodes: nodeRecords,
            internalEdges: internalEdges,
            outcomeEdges: restore.edges,
            boundaryInArcs: plannedBoundaryInArcs,
            boundaryOutArcs: plannedBoundaryOutArcs
          };
        }

        _unfoldSingleOpaqueTransition(opaqueNodeOrId) {
          const opaqueNode = typeof opaqueNodeOrId === 'string'
            ? this.cy.getElementById(opaqueNodeOrId)
            : opaqueNodeOrId;

          if (!opaqueNode || opaqueNode.length === 0) return null;
          const consumedSubnet = opaqueNode.data('consumedSubnet') || opaqueNode.data('consumedSubgraph');
          if (!consumedSubnet) return null;
          const opaqueId = opaqueNode.id();
          const self = this;

          if (consumedSubnet.outcomeRestore) {
            const restore = consumedSubnet.outcomeRestore;
            const summaries = restore.version === 1 ? [{ summaryId: restore.summaryId, destinationId: restore.destinationId }] : restore.summaries;
            if (!Array.isArray(summaries) || !summaries.length) return null;
            const expected = [
              [opaqueId + '__outcome_0', restore.entryId, opaqueId],
              [opaqueId + '__outcome_1', opaqueId, restore.exitId],
              ...summaries.flatMap((item, index) => [
                [opaqueId + '__outcome_' + (2 + 2 * index), restore.entryId, item.summaryId],
                [opaqueId + '__outcome_' + (3 + 2 * index), item.summaryId, item.destinationId]
              ])
            ];
            const interfaceIntact = expected.every(([id, source, target]) => {
              const edge = self.cy.getElementById(id);
              return edge.length && edge.isEdge() && edge.source().id() === source && edge.target().id() === target &&
                Number(edge.data('weight') === undefined ? 1 : edge.data('weight')) === 1;
            });
            const summaryNodes = summaries.map(item => this.cy.getElementById(item.summaryId));
            const internalEdges = restore.version === 5 ? consumedSubnet.internalEdges : [];
            const validSummaries = summaries.every((item, index) => {
              const summary = summaryNodes[index], metadata = summary.length ? (summary.data('metadata') || {}) : {};
              return item.summaryId === opaqueId + (index ? '__exception_' + index : '__exception') && summary.length &&
                metadata.exception_alternative === true && metadata.exception_alternative_of === opaqueId && summary.connectedEdges().length === 2;
            });
            if (![1, 2, 3, 4, 5].includes(restore.version) || !validSummaries ||
                opaqueNode.connectedEdges().length !== 2 || !interfaceIntact ||
                !Array.isArray(restore.edges) || !Array.isArray(consumedSubnet.nodes) ||
                (restore.version === 5 && !Array.isArray(internalEdges)) ||
                (consumedSubnet.consumedCompounds !== undefined && !Array.isArray(consumedSubnet.consumedCompounds))) return null;
            const restorationPlan = this._prepareOutcomeUnfoldPlan(
              opaqueNode, consumedSubnet, restore, summaries, internalEdges
            );
            if (!restorationPlan) return null;
            summaryNodes.forEach(summary => summary.connectedEdges().remove());
            opaqueNode.connectedEdges().remove();
            summaryNodes.forEach(summary => summary.remove());
            opaqueNode.remove();
            restorationPlan.compounds.forEach(item => self.cy.add(item));
            restorationPlan.nodes.forEach(item => self.cy.add(item));
            restorationPlan.internalEdges.forEach(item => self.cy.add(item));
            restorationPlan.outcomeEdges.forEach(item => self.cy.add(item));
            restorationPlan.boundaryInArcs.forEach((item, index) =>
              self._reinjectBoundaryArc(item.sourceId, item.targetId, item.arc, index));
            restorationPlan.boundaryOutArcs.forEach((item, index) =>
              self._reinjectBoundaryArc(item.sourceId, item.targetId, item.arc, index));
            return { opaqueId, restoredSubnet: consumedSubnet, preserveViewport: true };
          }

          const customName = opaqueNode.data('custom_name') ||
            (consumedSubnet && consumedSubnet.custom_name) ||
            (this.rememberedCustomNames && this.rememberedCustomNames.get(opaqueId));

          if (customName) {
            this._rememberCustomName(opaqueNode, customName);
          }

          // 1. Remove all incident boundary edges connected to the opaque transition
          const incidentEdges = opaqueNode.connectedEdges();
          incidentEdges.forEach(function(e) {
            if (e.inside()) self.cy.remove(e);
          });

          // 2. Remove the opaque transition itself
          if (opaqueNode.inside()) {
            self.cy.remove(opaqueNode);
          }

          // 3. Re-inject consumed compound containers (if any were pruned during cross-boundary fold)
          if (Array.isArray(consumedSubnet.consumedCompounds)) {
            consumedSubnet.consumedCompounds.forEach(function(cDef) {
              if (self.cy.getElementById(cDef.data.id).length === 0) {
                self.cy.add(cDef);
              }
            });
          }

          // 4. Re-inject consumed nodes
          if (Array.isArray(consumedSubnet.nodes)) {
            consumedSubnet.nodes.forEach(function(nDef) {
              if (self.cy.getElementById(nDef.data.id).length === 0) {
                const nodeCopy = JSON.parse(JSON.stringify(nDef));
                if (nodeCopy.classes) {
                  nodeCopy.classes = nodeCopy.classes.replace(/\bcollapsed-child\b/g, '').trim();
                }
                if (nodeCopy.data) {
                  delete nodeCopy.data.is_collapsed_child;
                  if (nodeCopy.data.original_label) {
                    nodeCopy.data.label = nodeCopy.data.original_label;
                  }
                }
                self.cy.add(nodeCopy);
              }
            });
          }

          // 5. Re-inject consumed internal edges
          if (Array.isArray(consumedSubnet.internalEdges)) {
            consumedSubnet.internalEdges.forEach(function(eDef) {
              if (self.cy.getElementById(eDef.data.id).length === 0) {
                const src = self.cy.getElementById(eDef.data.source);
                const tgt = self.cy.getElementById(eDef.data.target);
                if (src.length > 0 && tgt.length > 0) {
                  self.cy.add(eDef);
                }
              }
            });
          }

          // 6. Re-inject boundary in arcs (skip if targetId was opaqueId and no originalTargetId)
          if (Array.isArray(consumedSubnet.boundaryInArcs)) {
            consumedSubnet.boundaryInArcs.forEach(function(bArc, idx) {
              const origTarget = bArc.originalTargetId || (bArc.targetId !== opaqueId ? bArc.targetId : null);
              if (!origTarget) return;
              self._reinjectBoundaryArc(bArc.sourceId, origTarget, bArc, idx);
            });
          }

          // 7. Re-inject boundary out arcs (skip if sourceId was opaqueId and no originalSourceId)
          if (Array.isArray(consumedSubnet.boundaryOutArcs)) {
            consumedSubnet.boundaryOutArcs.forEach(function(bArc, idx) {
              const origSource = bArc.originalSourceId || (bArc.sourceId !== opaqueId ? bArc.sourceId : null);
              if (!origSource) return;
              self._reinjectBoundaryArc(origSource, bArc.targetId, bArc, idx);
            });
          }

          return { opaqueId: opaqueId, restoredSubnet: consumedSubnet };
        }

        _unfoldSingleComponent(opaqueNodeOrId) {
          return this._unfoldSingleOpaqueTransition(opaqueNodeOrId);
        }

        executeComponentLocalUnfold(targetNodeOrId) {
          const targetNode = typeof targetNodeOrId === 'string'
            ? this.cy.getElementById(targetNodeOrId)
            : targetNodeOrId;

          if (!targetNode || targetNode.length === 0) {
            return { success: false, reason: "Target node not found." };
          }

          // Case A: Target is a Collapsed Compound State (or the collapsed child of one)
          let targetCompoundNode = null;
          if (this.isCollapsedCompound(targetNode)) {
            targetCompoundNode = targetNode;
          } else if (this.isCollapsedChild(targetNode)) {
            const pId = targetNode.data('parent');
            if (pId) {
              const pNode = this.cy.getElementById(pId);
              if (pNode && pNode.length > 0 && this.isCollapsedCompound(pNode)) {
                targetCompoundNode = pNode;
              }
            }
          }

          if (targetCompoundNode) {
            const compoundId = targetCompoundNode.id();
            let internalOpaque = this._findInternalOpaqueChild(compoundId);
            let unfoldedCount = 0;
            while (internalOpaque) {
              const res = this._unfoldSingleOpaqueTransition(internalOpaque);
              if (!res) {
                return {
                  success: false,
                  reason: `Failed to unfold internal opaque transition '${internalOpaque.id()}'.`
                };
              }
              unfoldedCount++;
              internalOpaque = this._findInternalOpaqueChild(compoundId);
            }
            this._updateCollapsedCompoundStates();
            const newSM = this.calculateSMScore();
            return {
              success: true,
              type: 'collapsed_compound',
              compoundId: compoundId,
              unfoldedCount: unfoldedCount,
              sm_score: newSM
            };
          }

          // Case B: Target is an opaque transition node
          if (this.isOpaqueTransition(targetNode)) {
            const opaqueId = targetNode.id();
            const res = this._unfoldSingleOpaqueTransition(targetNode);
            if (!res) {
              return { success: false, reason: "Failed to unfold opaque transition." };
            }
            this._updateCollapsedCompoundStates();
            const newSM = this.calculateSMScore();
            return {
              success: true,
              type: 'opaque_transition',
              opaqueId: opaqueId,
              unfoldedOpaqueId: opaqueId,
              sm_score: newSM,
              preserveViewport: res.preserveViewport === true
            };
          }

          return { success: false, reason: "Target is neither an opaque transition nor a collapsed compound." };
        }

        _isProtectedExceptionTransition(node) {
          if (!node || !node.length || !node.hasClass('transition')) return false;
          const data = node.data(), metadata = data.metadata || {};
          if (data.exception_alternative === true || metadata.exception_alternative === true) return true;
          return this.cy.nodes('.transition').some(other => {
            const value = other.data(), otherMetadata = value.metadata || {};
            return (value.exception_alternative === true || otherMetadata.exception_alternative === true) &&
              (value.exception_alternative_of || otherMetadata.exception_alternative_of) === node.id();
          });
        }

        canSinglePlaceContract(placeNode) {
          if (!placeNode || typeof placeNode.hasClass !== 'function' || !placeNode.hasClass('place')) {
            return { ok: false, reason: "Target is not a Petri net place." };
          }

          const tokens = parseInt(placeNode.data('initial_tokens') || 0, 10);
          if (tokens > 0) {
            return { ok: false, reason: "Cannot contract marked start/source places (tokens > 0)." };
          }

          const inArcs = placeNode.incomers('edge');
          const outArcs = placeNode.outgoers('edge');

          if (inArcs.length !== 1 || outArcs.length !== 1) {
            return {
              ok: false,
              reason: `Single-Place Contraction requires exactly 1 input and 1 output arc (has ${inArcs.length} in, ${outArcs.length} out).`
            };
          }

          const t_src = inArcs[0].source();
          const t_snk = outArcs[0].target();

          if (!t_src.hasClass('transition') || !t_snk.hasClass('transition')) {
            return { ok: false, reason: "Connected nodes must both be transitions to preserve bipartite structure." };
          }

          if (this._isProtectedExceptionTransition(t_src) || this._isProtectedExceptionTransition(t_snk))
            return { ok: false, reason: 'The sequence contains an exception outcome requiring preservation.' };

          if (t_src.id() === t_snk.id()) {
            return { ok: false, reason: "Self-loop transition detected; requires loop reduction rule." };
          }

          const hasAlternative = this.cy.nodes().some(function(node) {
            const metadata = node.data('metadata') || {};
            const owner = node.data('exception_alternative_of') || metadata.exception_alternative_of;
            return (node.data('exception_alternative') === true || metadata.exception_alternative === true) &&
              (owner === t_src.id() || owner === t_snk.id());
          });
          if (hasAlternative) return { ok: false, reason: 'The sequence has an exception outcome requiring preservation.' };

          // Source transition must only output to this place
          const t_src_out = t_src.outgoers('edge');
          if (t_src_out.length !== 1) {
            return {
              ok: false,
              reason: `Preceding transition '${t_src.data('label')}' branches to multiple places (${t_src_out.length}).`
            };
          }

          // Sink transition must only input from this place
          const t_snk_in = t_snk.incomers('edge');
          if (t_snk_in.length !== 1) {
            return {
              ok: false,
              reason: `Succeeding transition '${t_snk.data('label')}' has multiple inputs (${t_snk_in.length}).`
            };
          }

          // Function boundary constraint:
          // Do not allow a place to fold when one of its neighbor transitions belongs to another function
          // unless that function is folded into a single component node.
          const parentPlace = placeNode.data('parent') || null;
          const parentSrc = t_src.data('parent') || null;
          const parentSnk = t_snk.data('parent') || null;

          if (parentSrc !== null && parentSrc !== parentPlace) {
            if (!this._isFunctionAtomicForBoundary(parentSrc)) {
              return {
                ok: false,
                reason: `Preceding transition belongs to function container '${parentSrc}', which is not yet folded into a single component node.`
              };
            }
          }
          if (parentSnk !== null && parentSnk !== parentPlace) {
            if (!this._isFunctionAtomicForBoundary(parentSnk)) {
              return {
                ok: false,
                reason: `Succeeding transition belongs to function container '${parentSnk}', which is not yet folded into a single component node.`
              };
            }
          }

          return { ok: true, t_src: t_src, t_snk: t_snk, inArc: inArcs[0], outArc: outArcs[0] };
        }

        hasAdjacentExceptionAlternative(place) {
          if (!place || !place.hasClass('place')) return false;
          const inputOwners = place.incomers('edge').map(edge => edge.source().id());
          const outputOwners = place.outgoers('edge').map(edge => edge.target().id());
          return this.cy.nodes('.transition').some(node => {
            const metadata = node.data('metadata') || {};
            const owner = node.data('exception_alternative_of') || metadata.exception_alternative_of;
            return (node.data('exception_alternative') === true || metadata.exception_alternative === true) &&
              (inputOwners.includes(owner) || outputOwners.includes(owner) || outputOwners.includes(node.id()));
          });
        }

        // Only a single, shared, validated escape destination is supported here.
        canFoldSequenceWithException(place) {
          const fail = reason => ({ ok: false, reason });
          if (!place || !place.hasClass('place') || Number(place.data('initial_tokens') || 0) !== 0 || Number(place.data('tokens') || 0) !== 0)
            return fail('The selected place must be an unmarked place.');
          const incoming = place.incomers('edge');
          const outgoing = place.outgoers('edge');
          if (incoming.length !== 1) return fail('The sequence needs one incoming arc.');
          const src = incoming[0].source();
          const normal = outgoing.filter(edge => {
            const m = edge.target().data('metadata') || {};
            return !(edge.target().data('exception_alternative') === true || m.exception_alternative === true);
          });
          if (normal.length !== 1) return fail('The sequence needs one normal successor.');
          const snk = normal[0].target();
          if (!src.hasClass('transition') || !snk.hasClass('transition') || src.id() === snk.id() ||
              src.incomers('edge').length !== 1 || src.outgoers('edge').length !== 1 ||
              snk.incomers('edge').length !== 1 || snk.outgoers('edge').length !== 1)
            return fail('The normal sequence has an unsupported interface.');
          const parent = place.data('parent') || null;
          if ((src.data('parent') || null) !== parent || (snk.data('parent') || null) !== parent)
            return fail('The sequence crosses a function boundary.');
          const entry = src.incomers('edge')[0].source();
          const exit = snk.outgoers('edge')[0].target();
          if (!entry.hasClass('place') || !exit.hasClass('place')) return fail('The sequence boundary must be places.');
          const alternatives = this.cy.nodes().filter(n => {
            const m = n.data('metadata') || {};
            return (n.data('exception_alternative') === true || m.exception_alternative === true) &&
              [src.id(), snk.id()].includes(n.data('exception_alternative_of') || m.exception_alternative_of);
          });
          if (!alternatives.length) return fail('No exception alternative belongs to this sequence.');
          if (typeof this.classifyEscapingExceptions !== 'function') return fail('Exception classification is unavailable.');
          const classification = this.classifyEscapingExceptions(this.cy, this.expandedNodes);
          if (!alternatives.every(alt => classification.selected.contains(alt)))
            return fail(classification.reason || 'An exception alternative is not a validated escaping route.');
          const destinations = new Set();
          const unit = edge => Number(edge.data('weight') === undefined ? 1 : edge.data('weight')) === 1;
          const normalWeights = [src, snk].map(n => Number(n.data('tau') === undefined ? 1 : n.data('tau')));
          if (!normalWeights.every(value => Number.isFinite(value) && value >= 0)) return fail('Invalid transition contribution.');
          const normalEdges = [incoming[0], normal[0], src.incomers('edge')[0], snk.outgoers('edge')[0]];
          if (!normalEdges.every(unit)) return fail('Weighted sequence interfaces are unsupported.');
          for (const alt of alternatives) {
            const m = alt.data('metadata') || {};
            const owner = alt.data('exception_alternative_of') || m.exception_alternative_of;
            const expectedInput = owner === src.id() ? entry : place;
            const ins = alt.incomers('edge'), outs = alt.outgoers('edge');
            if ((alt.data('parent') || null) !== parent || !alt.hasClass('transition') ||
                Number(alt.data('tau') === undefined ? (m.tau === undefined ? 0 : m.tau) : alt.data('tau')) !== 0 ||
                ins.length !== 1 || outs.length !== 1 || ins[0].source().id() !== expectedInput.id() ||
                !outs[0].target().hasClass('place') || !unit(ins[0]) || !unit(outs[0]) ||
                (alt.data('exception_alternative_of') && m.exception_alternative_of && alt.data('exception_alternative_of') !== m.exception_alternative_of))
              return fail('An exception alternative has an unsupported or ambiguous interface.');
            destinations.add(outs[0].target().id());
          }
          if (normal.length + alternatives.filter(a => a.incomers('edge')[0].source().id() === place.id()).length !== outgoing.length)
            return fail('Exception alternatives require a complete interface.');
          const destinationNodes = Array.from(destinations, id => this.cy.getElementById(id));
          if (destinationNodes.some(destination => destination.id() === entry.id() || destination.id() === place.id() || destination.id() === exit.id()))
            return fail('An exception destination overlaps the normal sequence.');
          // A route with uncertain synchronization or weight cannot prove escape.
          const reaches = (start, target) => {
            const pending = [start.id()], seen = new Set();
            while (pending.length) {
              const id = pending.pop();
              if (id === target.id()) return true;
              if (seen.has(id)) continue;
              seen.add(id);
              const n = this.cy.getElementById(id), edges = n.outgoers('edge');
              if (n.hasClass('transition') && (n.incomers('edge').length !== 1 || edges.length !== 1)) return null;
              if (edges.some(e => !unit(e))) return null;
              edges.forEach(e => pending.push(e.target().id()));
            }
            return false;
          };
          if (destinationNodes.some(destination => reaches(destination, entry) !== false))
            return fail('The exception route cannot be proven to escape the sequence.');
          return { ok: true, src, snk, entry, exit, alternatives, destinations: destinationNodes, parent };
        }

        executeSequenceWithException(place) {
          const check = this.canFoldSequenceWithException(place);
          if (!check.ok) return { success: false, message: check.reason };
          const { src, snk, entry, exit, alternatives, destinations, parent } = check;
          let stepNumber = this.stepCounter;
          let id;
          do {
            id = 'c_' + String(++stepNumber).padStart(2, '0');
          } while ([id, ...destinations.map((_, index) => id + (index ? '__exception_' + index : '__exception')), ...Array.from({length: 2 + 2 * destinations.length}, (_, index) => id + '__outcome_' + index)]
            .some(candidate => this.cy.getElementById(candidate).length));
          this.stepCounter = stepNumber;
          const allocation = { stepNumber };
          const summaries = destinations.map((destination, index) => ({
            summaryId: id + (index ? '__exception_' + index : '__exception'), destinationId: destination.id()
          }));
          const consumed = this.cy.collection().union(place).union(src).union(snk).union(alternatives);
          const nodes = consumed.jsons().map(item => JSON.parse(JSON.stringify(item)));
          const originalEdges = consumed.connectedEdges().jsons().map(item => JSON.parse(JSON.stringify(item)));
          const weight = Number(src.data('tau') === undefined ? 1 : src.data('tau')) + Number(snk.data('tau') === undefined ? 1 : snk.data('tau'));
          const subnet = { stepNumber: allocation.stepNumber, opaqueId: id, componentType: 'Sequence', omega: 0, tau: weight,
            consumedPlaceId: place.id(), consumedTransIds: [src.id(), snk.id()], parentCompound: parent,
            nodes, internalEdges: [], boundaryInArcs: [], boundaryOutArcs: [],
            outcomeRestore: summaries.length === 1
              ? { version: 1, summaryId: summaries[0].summaryId, entryId: entry.id(), exitId: exit.id(), destinationId: summaries[0].destinationId, edges: originalEdges }
              : { version: 2, summaries, entryId: entry.id(), exitId: exit.id(), edges: originalEdges } };
          const pos = Object.assign({}, place.position());
          consumed.remove();
          const node = this._createOpaqueComponentNode({ opaqueId: id, label: id,
            rawLabel: (src.data('raw_label') || src.id()) + ' ; ' + (snk.data('raw_label') || snk.id()),
            tau: weight, omega: 0, componentType: 'Sequence', parentId: parent, consumedSubnet: subnet, position: pos });
          node.data('fillcolor', '#999999');
          summaries.forEach((item, index) => {
            const summary = { id: item.summaryId, label: 'exception', fillcolor: '#ffffff', tau: 0, metadata: { exception_alternative: true, exception_alternative_of: id } };
            if (parent) summary.parent = parent;
            this.cy.add({ group: 'nodes', data: summary, classes: 'transition', position: { x: pos.x + 40, y: pos.y + 40 * index } });
          });
          [[entry.id(), id], [id, exit.id()], ...summaries.flatMap(item => [[entry.id(), item.summaryId], [item.summaryId, item.destinationId]])].forEach((pair, index) => {
            this.cy.add({ group: 'edges', data: { id: id + '__outcome_' + index, source: pair[0], target: pair[1], weight: 1 }, classes: 'arc' });
          });
          return { success: true, node, step: subnet, preserveViewport: true, exceptionOutcomes: true };
        }

        canContractPlace(placeNode) {
          return this.canSinglePlaceContract(placeNode);
        }

        executeSinglePlaceContraction(placeNode) {
          const check = this.canSinglePlaceContract(placeNode);
          if (!check.ok) {
            return { success: false, message: check.reason };
          }

          const t_src = check.t_src;
          const t_snk = check.t_snk;
          const inArc = check.inArc;
          const outArc = check.outArc;

          this.stepCounter++;
          const stepNum = this.stepCounter;
          const opaqueId = 'c_' + String(stepNum).padStart(2, '0');

          // 1. Calculate weights per ProM / Lassen Definition 21 (default omega = 0.0)
          const tauSrc = parseFloat(t_src.data('tau') !== undefined ? t_src.data('tau') : 1.0);
          const tauSnk = parseFloat(t_snk.data('tau') !== undefined ? t_snk.data('tau') : 1.0);
          const omega = this.cfg.sequence;
          const accumulatedTau = parseFloat((omega + tauSrc + tauSnk).toFixed(2));

          // 2. Discover parent compound container via Lowest Common Ancestor (P4)
          const parentPlace = placeNode.data('parent') || null;
          const parentSrc = t_src.data('parent') || null;
          const parentSnk = t_snk.data('parent') || null;
          const parentId = this._findLowestCommonAncestor(parentSrc, parentSnk);

          // 3. Serialize boundary arcs and consumed subnet BEFORE any mutations occur
          const boundaryInArcs = t_src.incomers('edge').map(function(edge) {
            return {
              edgeId: edge.id(),
              sourceId: edge.source().id(),
              targetId: opaqueId,
              originalTargetId: t_src.id(),
              weight: edge.data('weight') || 1,
              classes: edge.classes().join(' ')
            };
          });

          const boundaryOutArcs = t_snk.outgoers('edge').map(function(edge) {
            return {
              edgeId: edge.id(),
              sourceId: opaqueId,
              originalSourceId: t_snk.id(),
              targetId: edge.target().id(),
              weight: edge.data('weight') || 1,
              classes: edge.classes().join(' ')
            };
          });

          const consumedNodes = [
            { group: 'nodes', data: Object.assign({}, placeNode.data()), classes: placeNode.classes().join(' '), position: Object.assign({}, placeNode.position()) },
            { group: 'nodes', data: Object.assign({}, t_src.data()), classes: t_src.classes().join(' '), position: Object.assign({}, t_src.position()) },
            { group: 'nodes', data: Object.assign({}, t_snk.data()), classes: t_snk.classes().join(' '), position: Object.assign({}, t_snk.position()) }
          ];

          const consumedInternalEdges = [
            { group: 'edges', data: Object.assign({}, inArc.data()), classes: inArc.classes().join(' ') },
            { group: 'edges', data: Object.assign({}, outArc.data()), classes: outArc.classes().join(' ') }
          ];

          // Check if any compound container has all its children consumed by this cross-boundary fold
          const consumedCompounds = [];
          const self = this;
          [parentSrc, parentSnk, parentPlace].forEach(function(pCompId) {
            if (pCompId && pCompId !== parentId && !consumedCompounds.some(function(c) { return c.data.id === pCompId; })) {
              const pNode = self.cy.getElementById(pCompId);
              const remaining = self.cy.nodes().filter(function(n) {
                return n.data('parent') === pCompId &&
                  n.id() !== t_src.id() &&
                  n.id() !== t_snk.id() &&
                  n.id() !== placeNode.id();
              });
              if (remaining.length === 0 && pNode.length > 0) {
                consumedCompounds.push({
                  group: 'nodes',
                  data: Object.assign({}, pNode.data()),
                  classes: pNode.classes().join(' '),
                  position: Object.assign({}, pNode.position())
                });
              }
            }
          });

          const consumedSubnet = {
            stepNumber: stepNum,
            opaqueId: opaqueId,
            componentType: 'Sequence',
            omega: omega,
            tau: accumulatedTau,
            consumedPlaceId: placeNode.id(),
            consumedTransIds: [t_src.id(), t_snk.id()],
            parentCompound: parentId,
            consumedCompounds: consumedCompounds,
            nodes: consumedNodes,
            internalEdges: consumedInternalEdges,
            boundaryInArcs: boundaryInArcs,
            boundaryOutArcs: boundaryOutArcs
          };

          // 4. Remove consumed elements and emptied compound containers
          consumedCompounds.forEach(function(c) {
            const pNode = self.cy.getElementById(c.data.id);
            if (pNode.inside()) self.cy.remove(pNode);
          });
          if (inArc.inside()) this.cy.remove(inArc);
          if (outArc.inside()) this.cy.remove(outArc);
          if (placeNode.inside()) this.cy.remove(placeNode);
          if (t_src.inside()) this.cy.remove(t_src);
          if (t_snk.inside()) this.cy.remove(t_snk);

          // 5. Create new opaque transition node
          const rawSrc = t_src.data('raw_label') || t_src.data('label') || t_src.id();
          const rawSnk = t_snk.data('raw_label') || t_snk.data('label') || t_snk.id();
          const opaqueNode = this._createOpaqueComponentNode(
            opaqueId, opaqueId, `${rawSrc} ; ${rawSnk}`, accumulatedTau, omega, 'Sequence', parentId, consumedSubnet
          );

          // 6. Connect boundary arcs to new opaque transition
          boundaryInArcs.forEach(function(bArc, idx) {
            self.cy.add({
              group: 'edges',
              data: {
                id: `arc_in_${opaqueId}_${idx}`,
                source: bArc.sourceId,
                target: opaqueId,
                weight: bArc.weight
              },
              classes: bArc.classes || 'arc'
            });
          });

          boundaryOutArcs.forEach(function(bArc, idx) {
            self.cy.add({
              group: 'edges',
              data: {
                id: `arc_out_${opaqueId}_${idx}`,
                source: opaqueId,
                target: bArc.targetId,
                weight: bArc.weight
              },
              classes: bArc.classes || 'arc'
            });
          });

          const isCollapsed = parentId ? Boolean(this.cy.getElementById(parentId).hasClass('collapsed-compound')) : false;
          consumedSubnet.isCompoundCollapsed = isCollapsed;

          return {
            success: true,
            message: `Folded sequence into '${opaqueId}'`,
            step: consumedSubnet,
            node: opaqueNode,
            isCompoundCollapsed: isCollapsed
          };
        }

        detectChoiceCandidates(placeNode, allowExceptionOwners = false) {
          if (!placeNode || !placeNode.hasClass('place')) {
            return { ok: false, reason: "Target is not a Petri net place." };
          }

          const tokens = parseInt(placeNode.data('initial_tokens') || 0, 10);
          if (tokens > 0) {
            return { ok: false, reason: "Cannot contract marked start/source places (tokens > 0)." };
          }

          const self = this;
          const validBundles = [];

          function isContainedChoiceBundle(sourcePlace, targetPlace, transitions) {
            if (!sourcePlace || !targetPlace || transitions.length < 2) return false;

            const eligibleFunctionParent = placeNode.data('parent') || null;
            const functionParent = transitions[0].data('parent') || null;
            if (functionParent !== eligibleFunctionParent) return false;
            if (transitions.some(function(transition) {
              return (transition.data('parent') || null) !== functionParent;
            })) {
              return false;
            }

            const sourceParent = sourcePlace.data('parent') || null;
            const targetParent = targetPlace.data('parent') || null;
            if (!functionParent) {
              return placeNode.id() === sourcePlace.id() && sourceParent === null && targetParent === null;
            }

            const functionContainer = self.cy.getElementById(functionParent);
            if (!functionContainer || functionContainer.length === 0) return false;
            const callerParent = functionContainer.data('parent') || null;
            const isRetainedFunctionOrCallerPlace = function(parentId) {
              return parentId === functionParent || parentId === callerParent;
            };
            return isRetainedFunctionOrCallerPlace(sourceParent) && isRetainedFunctionOrCallerPlace(targetParent);
          }

          function addBundle(sourcePlace, targetPlace, transitions) {
            if (!sourcePlace || !targetPlace || !Array.isArray(transitions) || transitions.length < 2) {
              return;
            }

            const sourceId = sourcePlace.id();
            const targetId = targetPlace.id();
            const sourceKey = `${sourceId}::${targetId}`;
            const existing = validBundles.find(function(bundle) {
              return bundle.sourcePlaceId === sourceId && bundle.targetPlaceId === targetId;
            });
            const combinedTransitions = existing
              ? existing.transitions.concat(transitions)
              : transitions.slice();
            const uniqueTransitions = Array.from(new Set(combinedTransitions.map(function(t) { return t.id(); }))).map(function(id) {
              return self.cy.getElementById(id);
            }).filter(Boolean);
            if (uniqueTransitions.some(transition => {
              const m = transition.data('metadata') || {};
              return transition.data('exception_alternative') === true || m.exception_alternative === true ||
                (!allowExceptionOwners && self._isProtectedExceptionTransition(transition));
            })) return;
            if (!isContainedChoiceBundle(sourcePlace, targetPlace, uniqueTransitions)) return;
            if (existing) {
              existing.transitions = uniqueTransitions;
              return;
            }

            validBundles.push({
              sourcePlace: sourcePlace,
              sourcePlaceId: sourceId,
              targetPlace: targetPlace,
              targetPlaceId: targetId,
              transitions: transitions.slice()
            });
          }

          const outArcs = placeNode.outgoers('edge');
          if (outArcs.length >= 2) {
            const splitGroups = new Map();
            outArcs.forEach(function(edge) {
              const t = edge.target();
              if (!t.hasClass('transition')) return;

              const inArcs = t.incomers('edge');
              const outArcsT = t.outgoers('edge');
              if (inArcs.length !== 1 || outArcsT.length !== 1) return;

              const p_snk = outArcsT[0].target();
              if (!p_snk.hasClass('place')) return;
              if (p_snk.id() === placeNode.id()) return;

              const key = p_snk.id();
              if (!splitGroups.has(key)) {
                splitGroups.set(key, {
                  sourcePlace: placeNode,
                  targetPlace: p_snk,
                  transitions: []
                });
              }
              splitGroups.get(key).transitions.push(t);
            });

            splitGroups.forEach(function(group) {
              if (group.transitions.length >= 2) {
                addBundle(group.sourcePlace, group.targetPlace, group.transitions);
              }
            });
          }

          const inArcs = placeNode.incomers('edge');
          if (inArcs.length >= 2) {
            const mergeGroups = new Map();
            inArcs.forEach(function(edge) {
              const t = edge.source();
              if (!t.hasClass('transition')) return;

              const inArcsT = t.incomers('edge');
              const outArcsT = t.outgoers('edge');
              if (inArcsT.length !== 1 || outArcsT.length !== 1) return;

              const p_src = inArcsT[0].source();
              if (!p_src.hasClass('place')) return;
              if (p_src.id() === placeNode.id()) return;

              const key = p_src.id();
              if (!mergeGroups.has(key)) {
                mergeGroups.set(key, {
                  sourcePlace: p_src,
                  targetPlace: placeNode,
                  transitions: []
                });
              }
              mergeGroups.get(key).transitions.push(t);
            });

            mergeGroups.forEach(function(group) {
              if (group.transitions.length >= 2) {
                addBundle(group.sourcePlace, group.targetPlace, group.transitions);
              }
            });
          }

          validBundles.sort(function(a, b) {
            const leftKey = `${a.sourcePlaceId}::${a.targetPlaceId}`;
            const rightKey = `${b.sourcePlaceId}::${b.targetPlaceId}`;
            return leftKey.localeCompare(rightKey);
          });

          if (validBundles.length === 0) {
            const reason = outArcs.length >= 2
              ? "No parallel transitions converging on a shared sink place."
              : inArcs.length >= 2
                ? "No parallel transitions diverging from a shared source place."
                : "Choice reduction requires at least two parallel branches.";
            return { ok: false, reason: reason };
          }

          return { ok: true, bundles: validBundles };
        }

        canFoldChoiceWithException(place) {
          const fail = reason => ({ ok: false, reason });
          const found = this.detectChoiceCandidates(place, true);
          if (!found.ok) return found;
          for (const bundle of found.bundles) {
            const entry = bundle.sourcePlace, exit = bundle.targetPlace;
            const normal = bundle.transitions, parent = normal[0].data('parent') || null;
            const ids = new Set(normal.map(node => node.id()));
            const alternatives = this.cy.nodes('.transition').filter(node => {
              const m = node.data('metadata') || {};
              return (node.data('exception_alternative') === true || m.exception_alternative === true) &&
                ids.has(node.data('exception_alternative_of') || m.exception_alternative_of);
            });
            if (!alternatives.length) continue;
            if (typeof this.classifyEscapingExceptions !== 'function') return fail('Exception classification is unavailable.');
            const classification = this.classifyEscapingExceptions(this.cy, this.expandedNodes);
            if (!alternatives.every(alt => classification.selected.contains(alt))) return fail(classification.reason || 'An exception route is not a validated escape.');
            const unit = edge => Number(edge.data('weight') === undefined ? 1 : edge.data('weight')) === 1;
            if (!normal.every(node => (node.data('parent') || null) === parent && node.incomers('edge').length === 1 && node.outgoers('edge').length === 1 && node.incomers('edge')[0].source().id() === entry.id() && node.outgoers('edge')[0].target().id() === exit.id() && unit(node.incomers('edge')[0]) && unit(node.outgoers('edge')[0]) && Number.isFinite(Number(node.data('tau') === undefined ? 1 : node.data('tau'))) && Number(node.data('tau') === undefined ? 1 : node.data('tau')) >= 0)) return fail('The choice has an unsupported normal interface.');
            const destinations = new Set();
            for (const alt of alternatives) {
              const m = alt.data('metadata') || {}, ins = alt.incomers('edge'), outs = alt.outgoers('edge');
              if ((alt.data('parent') || null) !== parent || ins.length !== 1 || outs.length !== 1 || ins[0].source().id() !== entry.id() || !outs[0].target().hasClass('place') || !unit(ins[0]) || !unit(outs[0]) || Number(alt.data('tau') === undefined ? (m.tau === undefined ? 0 : m.tau) : alt.data('tau')) !== 0 || (alt.data('exception_alternative_of') && m.exception_alternative_of && alt.data('exception_alternative_of') !== m.exception_alternative_of)) return fail('An exception alternative has an unsupported interface.');
              const destination = outs[0].target();
              if (destination.id() === entry.id() || destination.id() === exit.id()) return fail('An exception destination overlaps the normal choice.');
              destinations.add(destination.id());
            }
            return { ok:true, entry, exit, normal, alternatives, parent, destinations:Array.from(destinations, id => this.cy.getElementById(id)) };
          }
          return fail('No validated exception alternative belongs to a choice.');
        }

        canFoldWhileWithException(place) {
          const fail = reason => ({ok:false,reason});
          const candidate = this.detectWhileCandidates(place, true);
          if (!candidate.ok) return candidate;
          const normal = [candidate.t_src,candidate.t_loop,candidate.t_snk], parent = place.data('parent') || null;
          if (normal.some(node => (node.data('parent') || null) !== parent) || candidate.t_src.incomers('edge').length !== 1 || candidate.t_snk.outgoers('edge').length !== 1) return fail('The loop has an unsupported boundary.');
          const entry = candidate.t_src.incomers('edge')[0].source(), exit = candidate.t_snk.outgoers('edge')[0].target();
          if (!entry.hasClass('place') || !exit.hasClass('place') || entry.id() === place.id() || exit.id() === place.id()) return fail('The loop requires separate place boundaries.');
          const ids = new Set(normal.map(node => node.id()));
          const alternatives = this.cy.nodes('.transition').filter(node => { const m=node.data('metadata')||{}; return (node.data('exception_alternative')===true || m.exception_alternative===true) && ids.has(node.data('exception_alternative_of')||m.exception_alternative_of); });
          if (!alternatives.length) return fail('No exception alternative belongs to this loop.');
          if (typeof this.classifyEscapingExceptions !== 'function') return fail('Exception classification is unavailable.');
          const classification = this.classifyEscapingExceptions(this.cy,this.expandedNodes);
          if (!alternatives.every(alt => classification.selected.contains(alt))) return fail(classification.reason || 'An exception route is not a validated escape.');
          const unit = edge => Number(edge.data('weight') === undefined ? 1 : edge.data('weight')) === 1;
          if (!normal.every(node => node.connectedEdges().every(unit) && Number.isFinite(Number(node.data('tau')===undefined?1:node.data('tau'))) && Number(node.data('tau')===undefined?1:node.data('tau'))>=0)) return fail('The loop has an unsupported weighted interface.');
          const destinations = new Set();
          for (const alt of alternatives) {
            const m=alt.data('metadata')||{}, owner=alt.data('exception_alternative_of')||m.exception_alternative_of, ins=alt.incomers('edge'), outs=alt.outgoers('edge');
            const expected=owner===candidate.t_src.id()?entry:place;
            if ((alt.data('parent')||null)!==parent || ins.length!==1 || outs.length!==1 || ins[0].source().id()!==expected.id() || !outs[0].target().hasClass('place') || !unit(ins[0]) || !unit(outs[0]) || Number(alt.data('tau')===undefined?(m.tau===undefined?0:m.tau):alt.data('tau'))!==0 || (alt.data('exception_alternative_of') && m.exception_alternative_of && alt.data('exception_alternative_of')!==m.exception_alternative_of)) return fail('An exception alternative has an unsupported interface.');
            const destination=outs[0].target();
            if ([entry.id(),place.id(),exit.id()].includes(destination.id())) return fail('An exception destination overlaps the normal loop.');
            destinations.add(destination.id());
          }
          const outgoingAlternatives=alternatives.filter(alt=>alt.incomers('edge')[0].source().id()===place.id());
          if(place.outgoers('edge').length!==2+outgoingAlternatives.length) return fail('The loop has an incomplete outcome interface.');
          return {ok:true,entry,exit,normal,alternatives,parent,destinations:Array.from(destinations,id=>this.cy.getElementById(id)), innerPlace:place};
        }

        executeChoiceWithException(place) { return this._executeElementaryWithException(place, 'Choice'); }

        executeWhileWithException(place) { return this._executeElementaryWithException(place, 'While'); }

        _executeElementaryWithException(place, componentType) {
          const check = componentType === 'Choice' ? this.canFoldChoiceWithException(place) : this.canFoldWhileWithException(place);
          if (!check.ok) return {success:false, message:check.reason};
          const {entry, exit, normal, alternatives, parent, destinations} = check;
          let stepNumber = this.stepCounter, id;
          do {
            id = 'c_' + String(++stepNumber).padStart(2, '0');
          } while ([id, ...destinations.map((_, index) => id + (index ? '__exception_' + index : '__exception')), ...Array.from({length:2 + 2 * destinations.length}, (_, index) => id + '__outcome_' + index)].some(value => this.cy.getElementById(value).length));
          this.stepCounter = stepNumber;
          const summaries = destinations.map((destination,index) => ({ summaryId:id + (index ? '__exception_' + index : '__exception'), destinationId:destination.id() }));
          let consumed = this.cy.collection();
          normal.forEach(node => { consumed = consumed.union(node); });
          if (check.innerPlace) consumed = consumed.union(check.innerPlace);
          consumed = consumed.union(alternatives);
          const nodes = consumed.jsons().map(item => JSON.parse(JSON.stringify(item)));
          const edges = consumed.connectedEdges().jsons().map(item => JSON.parse(JSON.stringify(item)));
          const tau = normal.reduce((sum,node) => sum + Number(node.data('tau') === undefined ? 1 : node.data('tau')), 0);
          const subnet = {stepNumber, opaqueId:id, componentType, omega:0, tau, consumedTransIds:normal.map(node => node.id()), consumedPlaceId:check.innerPlace ? check.innerPlace.id() : undefined, parentCompound:parent, nodes, internalEdges:[], boundaryInArcs:[], boundaryOutArcs:[], outcomeRestore:{version:componentType === 'Choice' ? 3 : 4, summaries, entryId:entry.id(), exitId:exit.id(), edges}};
          const position = Object.assign({}, place.position());
          consumed.connectedEdges().remove();
          consumed.remove();
          const node = this._createOpaqueComponentNode({opaqueId:id, label:id, rawLabel:componentType.toLowerCase(), tau, omega:0, componentType, parentId:parent, consumedSubnet:subnet, position});
          node.data('fillcolor','#999999');
          summaries.forEach((item,index) => {
            const data = {id:item.summaryId,label:'exception',fillcolor:'#ffffff',tau:0,metadata:{exception_alternative:true,exception_alternative_of:id}};
            if (parent) data.parent = parent;
            this.cy.add({group:'nodes',data,classes:'transition',position:{x:position.x+40,y:position.y+40*index}});
          });
          [[entry.id(),id],[id,exit.id()],...summaries.flatMap(item => [[entry.id(),item.summaryId],[item.summaryId,item.destinationId]])].forEach((pair,index) => this.cy.add({group:'edges',data:{id:id+'__outcome_'+index,source:pair[0],target:pair[1],weight:1},classes:'arc'}));
          return {success:true,node,step:subnet,preserveViewport:true,exceptionOutcomes:true};
        }

        // Adheres to Lassen & van der Aalst (2008) Definition 21 (Order of Reductions):
        // Elementary reductions (Sequence -> Choice -> Loop) take precedence and must be
        // exhausted before evaluating SESE structural fold reductions.
        hasElementaryReductions(scopeId = null) {
          const self = this;
          const places = this.cy.nodes('.place').filter(function(place) {
            return !scopeId || self._getNodeAncestors(place.id()).includes(scopeId);
          });
          for (let i = 0; i < places.length; i++) {
            const p = places[i];
            if (self.canSinglePlaceContract(p).ok || self.canFoldSequenceWithException(p).ok) return true;
            if (self.detectChoiceCandidates(p).ok || self.canFoldChoiceWithException(p).ok) return true;
            if (self.detectWhileCandidates(p).ok || self.canFoldWhileWithException(p).ok) return true;
          }
          return false;
        }

        static get STRUCTURAL_DETECTORS() {
          return [
            {
              foldTypes: ['marked_graph', 'state_machine'],
              run: function(engine, scopeId, rejectionReasons) {
                const markedGraphReasons = [];
                const stateMachineReasons = [];
                const markedGraph = engine.detectMarkedGraphs(scopeId, markedGraphReasons);
                const stateMachine = engine.detectStateMachines(scopeId, stateMachineReasons);
                const preferredReasons = stateMachineReasons.length > 0
                  ? stateMachineReasons
                  : markedGraphReasons;
                if (Array.isArray(rejectionReasons) && rejectionReasons.length === 0 && preferredReasons.length > 0) {
                  rejectionReasons.push(preferredReasons[0]);
                }
                return {
                  exception_marked_graph: engine._getStructuralExceptionCandidates('MarkedGraph', scopeId, rejectionReasons),
                  exception_state_machine: engine._getStructuralExceptionCandidates('StateMachine', scopeId, rejectionReasons),
                  marked_graph: markedGraph,
                  state_machine: stateMachine
                };
              }
            },
            {
              foldTypes: ['well_structured'],
              run: function(engine, scopeId, rejectionReasons) {
                return {
                  exception_well_structured: engine._getStructuralExceptionCandidates('WellStructured', scopeId, rejectionReasons),
                  well_structured: engine.detectWellStructured(scopeId, rejectionReasons)
                };
              }
            },
            {
              foldTypes: ['unstructured'],
              run: function(engine, scopeId, rejectionReasons) {
                return {
                  exception_unstructured: engine._getStructuralExceptionCandidates('Unstructured', scopeId, rejectionReasons),
                  unstructured: engine.detectUnstructured(scopeId, rejectionReasons)
                };
              }
            }
          ];
        }

        _getStructuralExceptionCandidates(componentType, scopeId = null, rejectionReasons = null) {
          const detect = {
            MarkedGraph: () => this.detectMarkedGraphs(scopeId, rejectionReasons, true),
            StateMachine: () => this.detectStateMachines(scopeId, rejectionReasons, true),
            WellStructured: () => this.detectWellStructured(scopeId, rejectionReasons, true),
            Unstructured: () => this.detectUnstructured(scopeId, rejectionReasons, true)
          }[componentType];
          if (!detect) return [];
          return detect().flatMap(candidate => {
            const outcomeInterface = this._getStructuralExceptionInterface(candidate);
            if (!outcomeInterface.ok) {
              if (outcomeInterface.reason && rejectionReasons && rejectionReasons.length === 0) {
                rejectionReasons.push(outcomeInterface.reason);
              }
              return [];
            }
            return [Object.assign({}, candidate, { exceptionOutcomes: outcomeInterface.value })];
          });
        }

        _getStructuralExceptionInterface(candidate) {
          const fail = reason => ({ ok: false, reason });
          const nodeIds = candidate.nodes instanceof Set ? candidate.nodes : new Set(candidate.nodes || []);
          const transitionIds = new Set((candidate.compTrans || []).map(node => node.id()));
          if (!nodeIds.size || !transitionIds.size) return fail('The structural candidate has no complete normal subnet.');
          for (const nodeId of nodeIds) {
            const node = this.cy.getElementById(nodeId);
            if (!node || node.length === 0) return fail(`The structural candidate node '${nodeId}' no longer exists.`);
            if (node.connectedEdges().some(edge => Number(edge.data('weight') === undefined ? 1 : edge.data('weight')) !== 1)) {
              return fail(`The structural candidate has a non-unit arc at '${nodeId}'.`);
            }
          }
          const isExceptionAlternative = node => {
            const metadata = node.data('metadata') || {};
            return node.data('exception_alternative') === true || metadata.exception_alternative === true;
          };
          const alternatives = this.cy.nodes('.transition').filter(node => {
            if (!isExceptionAlternative(node)) return false;
            const metadata = node.data('metadata') || {};
            return transitionIds.has(node.data('exception_alternative_of') || metadata.exception_alternative_of);
          });
          if (!alternatives.length) return fail('No escaping exception alternative belongs to this structural component.');
          if (alternatives.some(node => nodeIds.has(node.id()))) return fail('The structural candidate contains an exception alternative inside its normal subnet.');
          if (typeof this.classifyEscapingExceptions !== 'function') return fail('Exception classification is unavailable.');
          const classification = this.classifyEscapingExceptions(this.cy, this.expandedNodes);
          if (!classification || !classification.selected || !alternatives.every(node => classification.selected.contains(node)))
            return fail(classification && classification.reason || 'A structural exception route is not a validated escaping route.');

          const source = this.cy.getElementById(candidate.sourceId);
          const sink = this.cy.getElementById(candidate.sinkId);
          if (!source.length || !sink.length) return fail('The structural component boundaries are missing.');
          let entry = source, exit = sink;
          if (source.hasClass('transition')) {
            const incoming = source.incomers('edge').filter(edge => !nodeIds.has(edge.source().id()));
            const outgoing = sink.outgoers('edge').filter(edge => !nodeIds.has(edge.target().id()));
            if (incoming.length !== 1 || outgoing.length !== 1 ||
                !incoming[0].source().hasClass('place') || !outgoing[0].target().hasClass('place'))
              return fail('The Marked Graph outcome interface requires one external entry and one external exit place.');
            entry = incoming[0].source();
            exit = outgoing[0].target();
          }
          if (!entry.hasClass('place') || !exit.hasClass('place') || entry.id() === exit.id())
            return fail('The structural outcome interface requires distinct entry and exit places.');
          const unit = edge => Number(edge.data('weight') === undefined ? 1 : edge.data('weight')) === 1;
          const destinations = new Map();
          for (const alternative of alternatives) {
            const metadata = alternative.data('metadata') || {};
            const ownerId = alternative.data('exception_alternative_of') || metadata.exception_alternative_of;
            const owner = this.cy.getElementById(ownerId);
            const incoming = alternative.incomers('edge'), outgoing = alternative.outgoers('edge');
            const tau = Number(alternative.data('tau') === undefined ? (metadata.tau === undefined ? 0 : metadata.tau) : alternative.data('tau'));
            if (!owner.length || !transitionIds.has(ownerId) || incoming.length !== 1 || outgoing.length !== 1 ||
                incoming[0].source().id() !== entry.id() || !outgoing[0].target().hasClass('place') ||
                !unit(incoming[0]) || !unit(outgoing[0]) || tau !== 0 ||
                (alternative.data('parent') || null) !== (owner.data('parent') || null))
              return fail(`Exception alternative '${alternative.id()}' has an unsupported structural interface.`);
            const destination = outgoing[0].target();
            if (nodeIds.has(destination.id()) || [entry.id(), exit.id()].includes(destination.id()))
              return fail(`Exception destination '${destination.id()}' overlaps the normal structural component.`);
            if (alternative.connectedEdges().some(edge => !unit(edge))) return fail('Weighted structural exception routes are unsupported.');
            destinations.set(destination.id(), destination);
          }
          for (const id of nodeIds) {
            const node = this.cy.getElementById(id);
            if (!node.length || node.connectedEdges().some(edge => !unit(edge)))
              return fail(`Structural component '${candidate.componentType}' has an unsupported weighted interface.`);
          }
          return {
            ok: true,
            value: {
              entryId: entry.id(),
              exitId: exit.id(),
              alternatives: alternatives.toArray(),
              destinations: Array.from(destinations.values()).sort((a, b) => a.id().localeCompare(b.id()))
            }
          };
        }

        getActiveStructuralCandidates(scopeId = null, rejectionReasons = null) {
          if (this.hasElementaryReductions(scopeId)) {
            return {};
          }
          for (const tier of LiveFoldReductionEngine.STRUCTURAL_DETECTORS) {
            const results = tier.run(this, scopeId, rejectionReasons);
            const totalCount = Object.values(results).reduce(function(sum, cands) {
              return sum + (cands ? cands.length : 0);
            }, 0);
            if (totalCount > 0) {
              return results;
            }
          }
          return {};
        }

        executeStructuralWithException(nodeOrSrc, snk, scopeId, componentType) {
          const candidates = this._getStructuralExceptionCandidates(componentType, scopeId, []);
          const candidate = this._findCandidateForNode(candidates, nodeOrSrc, snk);
          if (!candidate) return { success: false, message: `No eligible ${componentType} candidate with validated exception outcomes was found.` };
          if (componentType === 'MarkedGraph') return this.executeMarkedGraphContraction(candidate, null, scopeId);
          if (componentType === 'StateMachine') return this.executeStateMachineContraction(candidate, null, scopeId);
          if (componentType === 'WellStructured') return this.executeWellStructuredContraction(candidate, null, scopeId);
          if (componentType === 'Unstructured') return this.executeUnstructuredContraction(candidate, null, scopeId);
          return { success: false, message: `Unsupported exception-aware structural type '${componentType}'.` };
        }

        getFoldType(node, scopeId = null, rejectionReasons = null, structuralCandidates = null) {
          if (!node || typeof node.hasClass !== 'function') return null;

          if (node.hasClass('place')) {
            if (this.canSinglePlaceContract(node).ok) return 'sequence';
            if ((!scopeId || this._getNodeAncestors(node.id()).includes(scopeId)) && this.canFoldSequenceWithException(node).ok) return 'exception_sequence';
            if (this.detectChoiceCandidates(node).ok) return 'choice';
            if ((!scopeId || this._getNodeAncestors(node.id()).includes(scopeId)) && this.canFoldChoiceWithException(node).ok) return 'exception_choice';
            if ((!scopeId || this._getNodeAncestors(node.id()).includes(scopeId)) && this.canFoldWhileWithException(node).ok) return 'exception_while';
            if (this.detectWhileCandidates(node).ok) return 'while';
          }

          // SESE structural reductions are gated behind exhaustion of elementary reductions
          // per Lassen & van der Aalst (2008) Def. 21 to prevent premature structural folding.
          const activeStructural = structuralCandidates || this.getActiveStructuralCandidates(scopeId, rejectionReasons);
          const targetGroup = node.hasClass('place') ? 'place' : 'transition';
          const nodeId = node.id();

          for (const [foldType, candidates] of Object.entries(activeStructural)) {
            const meta = LiveFoldReductionEngine.FOLD_TYPE_REGISTRY[foldType];
            if (meta && (meta.targetGroup === targetGroup ||
                (scopeId && targetGroup === 'place' && foldType === 'marked_graph'))) {
              if (candidates.some(function(c) {
                return c.sourceId === nodeId || c.sinkId === nodeId || c.triggerId === nodeId;
              })) {
                return foldType;
              }
            }
          }

          return null;
        }

        executeBatchFold(placeIds, scopeId = null, rejectionReasons = null) {
          const requestedIds = Array.isArray(placeIds) ? placeIds.slice() : [];
          const folded = [];
          const skipped = [];
          const evaluatedIds = new Set();

          requestedIds.forEach((placeId) => {
            const id = String(placeId);
            if (evaluatedIds.has(id)) {
              skipped.push({ placeId: id, reason: 'Place ID was already included in this batch.' });
              return;
            }
            evaluatedIds.add(id);

            const place = this.cy.getElementById(id);
            if (!place || place.length === 0 || !place.inside()) {
              skipped.push({ placeId: id, reason: 'Place no longer exists.' });
              return;
            }
            if (!place.hasClass('place')) {
              skipped.push({ placeId: id, reason: 'Selected node is not a place.' });
              return;
            }

            const foldType = this.getFoldType(place, scopeId, rejectionReasons);
            const foldMeta = foldType && LiveFoldReductionEngine.FOLD_TYPE_REGISTRY[foldType];
            const scopedStructuralPlaceTrigger = Boolean(scopeId && foldType &&
              ['marked_graph', 'state_machine', 'well_structured', 'unstructured', 'exception_marked_graph', 'exception_state_machine', 'exception_well_structured', 'exception_unstructured'].includes(foldType));
            if (!foldMeta || (foldMeta.targetGroup !== 'place' && !scopedStructuralPlaceTrigger) ||
                typeof foldMeta.execute !== 'function') {
              skipped.push({ placeId: id, reason: 'No eligible place-targeted reduction.' });
              return;
            }

            const reduction = foldMeta.execute(this, place, scopeId);
            if (reduction && reduction.success) {
              folded.push({ placeId: id, foldType: foldType, componentId: reduction.step && reduction.step.opaqueId });
            } else {
              skipped.push({
                placeId: id,
                reason: reduction && reduction.message ? reduction.message : 'Reduction was not successful.'
              });
            }
          });

          return {
            success: folded.length > 0,
            folded: folded,
            skipped: skipped,
            message: folded.length > 0
              ? `Folded ${folded.length} place${folded.length === 1 ? '' : 's'}; skipped ${skipped.length}.`
              : `No places folded; skipped ${skipped.length}.`
          };
        }

        executeFoldEntireFunction(compoundIdOrNode) {
          const compoundId = typeof compoundIdOrNode === 'string'
            ? compoundIdOrNode
            : (compoundIdOrNode && typeof compoundIdOrNode.id === 'function' ? compoundIdOrNode.id() : null);
          const folded = [];
          const skipped = [];
          const rejectionReasons = [];
          let passes = 0;
          const compound = compoundId ? this.cy.getElementById(compoundId) : null;

          if (!compound || compound.length === 0 || !compound.hasClass('compound')) {
            return {
              success: false,
              complete: false,
              passes: passes,
              folded: folded,
              skipped: skipped,
              message: 'The selected function compound no longer exists.'
            };
          }

          if (this.isFunctionFoldedIntoSingleComponent(compound)) {
            return {
              success: false,
              complete: true,
              passes: passes,
              folded: folded,
              skipped: skipped,
              message: 'This function is already fully collapsed.'
            };
          }

          const nestedCompounds = compound.descendants().filter(function(node) {
            return node.hasClass('compound');
          }).sort((left, right) =>
            this._getNodeAncestors(right.id()).length - this._getNodeAncestors(left.id()).length
          );
          nestedCompounds.push(compound);
          nestedCompounds.forEach(function(functionNode) {
            const completion = this._completeOrdinarySingletonFunction(functionNode);
            if (completion) {
              folded.push({
                placeId: null,
                foldType: 'function_singleton',
                componentId: completion.opaqueId
              });
            }
          }, this);

          while (compound.inside() && !this.isFunctionFoldedIntoSingleComponent(compound)) {
            const descendantPlaces = compound.descendants().filter(function(node) {
              return node.hasClass('place');
            });
            if (descendantPlaces.length === 0) break;

            rejectionReasons.length = 0;
            const passResult = this.executeBatchFold(descendantPlaces.map(function(place) {
              return place.id();
            }), compoundId, rejectionReasons);
            passes++;
            folded.push.apply(folded, passResult.folded);
            skipped.push.apply(skipped, passResult.skipped);

            if (this.isFunctionFoldedIntoSingleComponent(compound) || !passResult.success) break;
          }

          const complete = compound.inside() && this.isFunctionFoldedIntoSingleComponent(compound);
          const success = folded.length > 0;
          const concreteSafetyRejection = rejectionReasons.find(function(reason) {
            return reason.includes('token-bearing interior place')
              || reason.includes('partially consumes protected nested function')
              || reason.includes('has an edge to') && reason.includes('outside the candidate');
          });
          const rejectionReason = concreteSafetyRejection
            || this._getFunctionScopeMultipleExitReason(compound)
            || rejectionReasons[0]
            || null;
          return {
            success: success,
            complete: complete,
            passes: passes,
            folded: folded,
            skipped: skipped,
            message: complete
              ? `Function '${compoundId}' is fully collapsed after ${folded.length} reduction${folded.length === 1 ? '' : 's'}.`
              : success
                ? `Function '${compoundId}' remains partially folded after ${folded.length} reduction${folded.length === 1 ? '' : 's'}; ${rejectionReason || 'no further elementary reduction or contained SESE region satisfied the function-scope rules.'}`
                : `No progress folding function '${compoundId}'; ${rejectionReason || 'no elementary reduction or contained SESE region satisfied the function-scope rules.'}`
          };
        }

        isPendingLoopHead(placeNode) {
          if (!placeNode || !placeNode.inside || !placeNode.inside()) return false;
          if (!placeNode.hasClass('place')) return false;

          // Check if there is a multi-hop directed cycle starting from placeNode that returns to placeNode
          const visited = new Set();
          const queue = [];
          placeNode.outgoers('node.transition').forEach(t => {
            const targets = t.outgoers('node.place');
            targets.forEach(p => {
              if (p.id() !== placeNode.id() && !visited.has(p.id())) {
                visited.add(p.id());
                queue.push(p);
              }
            });
          });

          while (queue.length > 0) {
            const current = queue.shift();
            const nextTransitions = current.outgoers('node.transition');
            for (let i = 0; i < nextTransitions.length; i++) {
              const nextPlaces = nextTransitions[i].outgoers('node.place');
              for (let j = 0; j < nextPlaces.length; j++) {
                const np = nextPlaces[j];
                if (np.id() === placeNode.id()) {
                  return true;
                }
                if (!visited.has(np.id())) {
                  visited.add(np.id());
                  queue.push(np);
                }
              }
            }
          }
          return false;
        }

        detectWhileCandidates(placeNode, allowExceptionOwners = false) {
          if (!placeNode || !placeNode.hasClass('place')) {
            return { ok: false, reason: "Target is not a Petri net place." };
          }

          const tokens = parseInt(placeNode.data('initial_tokens') || 0, 10);
          if (tokens > 0) {
            return { ok: false, reason: "Cannot contract marked start/source places (tokens > 0)." };
          }

          const inEdges = placeNode.incomers('edge');
          const outEdges = allowExceptionOwners ? placeNode.outgoers('edge').filter(edge => { const target = edge.target(), m = target.data('metadata') || {}; return !(target.data('exception_alternative') === true || m.exception_alternative === true); }) : placeNode.outgoers('edge');

          if (inEdges.length !== 2 || outEdges.length !== 2) {
            return {
              ok: false,
              reason: `While Loop Reduction requires a 2-in/2-out place (has ${inEdges.length} in, ${outEdges.length} out).`
            };
          }

          const inTransitions = inEdges.sources().filter(function(n) { return n.hasClass('transition'); });
          const outTransitions = outEdges.targets().filter(function(n) { return n.hasClass('transition'); });

          if (inTransitions.length !== 2 || outTransitions.length !== 2) {
            return { ok: false, reason: "Connected nodes must all be transitions." };
          }

          const inIds = new Set(inTransitions.map(function(t) { return t.id(); }));
          const sharedTransitions = outTransitions.filter(function(t) { return inIds.has(t.id()); });

          if (sharedTransitions.length !== 1) {
            return {
              ok: false,
              reason: `While Loop requires exactly 1 self-looping transition (found ${sharedTransitions.length}).`
            };
          }

          const t_loop = sharedTransitions[0];
          const t_src = inTransitions.filter(function(t) { return t.id() !== t_loop.id(); })[0];
          const t_snk = outTransitions.filter(function(t) { return t.id() !== t_loop.id(); })[0];

          if (!t_src || !t_snk) {
            return { ok: false, reason: "Could not identify distinct source and sink transitions." };
          }

          if (!allowExceptionOwners && [t_loop, t_src, t_snk].some(node => this._isProtectedExceptionTransition(node)))
            return { ok: false, reason: 'The loop contains an exception outcome requiring preservation.' };

          if (t_loop.incomers('edge').length !== 1 || t_loop.outgoers('edge').length !== 1) {
            return { ok: false, reason: `Loop transition '${t_loop.data('label')}' has extra incoming or outgoing arcs.` };
          }
          if (t_src.outgoers('edge').length !== 1) {
            return { ok: false, reason: `Source transition '${t_src.data('label')}' branches to multiple places (${t_src.outgoers('edge').length}).` };
          }
          if (t_snk.incomers('edge').length !== 1) {
            return { ok: false, reason: `Sink transition '${t_snk.data('label')}' has multiple inputs (${t_snk.incomers('edge').length}).` };
          }

          const parentPlace = placeNode.data('parent') || null;
          const parentLoop = t_loop.data('parent') || null;
          const parentSrc = t_src.data('parent') || null;
          const parentSnk = t_snk.data('parent') || null;

          const parents = [parentPlace, parentLoop, parentSrc, parentSnk].filter(function(p) { return p !== null; });
          const uniqueParents = Array.from(new Set(parents));

          const self = this;
          if (uniqueParents.length > 1 || (parentPlace === null && uniqueParents.length > 0) || (parentPlace !== null && uniqueParents.some(function(p) { return p !== parentPlace; }))) {
            for (let i = 0; i < uniqueParents.length; i++) {
              const pId = uniqueParents[i];
              if (pId !== parentPlace && !self.isFunctionFoldedIntoSingleComponent(pId)) {
                const fnNode = self.cy.getElementById(pId);
                const fnName = (fnNode && fnNode.length > 0)
                  ? (fnNode.data('function_name') || fnNode.data('label') || pId)
                  : pId;
                return {
                  ok: false,
                  reason: `Loop involves function '${fnName}', which is not yet folded into a single component node.`
                };
              }
            }
          }

          const tau_loop = parseFloat(t_loop.data('tau') !== undefined ? t_loop.data('tau') : 1.0);
          const tau_src = parseFloat(t_src.data('tau') !== undefined ? t_src.data('tau') : 1.0);
          const tau_snk = parseFloat(t_snk.data('tau') !== undefined ? t_snk.data('tau') : 1.0);

          const omega = parseFloat(((this.cfg.loop / 3.0) * tau_loop).toFixed(2));
          const tau_new = parseFloat((omega + tau_src + tau_snk + tau_loop).toFixed(2));

          return {
            ok: true,
            place: placeNode,
            t_loop: t_loop,
            t_src: t_src,
            t_snk: t_snk,
            tau_loop: tau_loop,
            tau_src: tau_src,
            tau_snk: tau_snk,
            omega: omega,
            tau_new: tau_new
          };
        }

        executeWhileContraction(placeNode) {
          const check = this.detectWhileCandidates(placeNode);
          if (!check.ok) {
            return { success: false, message: check.reason };
          }

          const t_loop = check.t_loop;
          const t_src = check.t_src;
          const t_snk = check.t_snk;
          const omega = check.omega;
          const tau_new = check.tau_new;

          this.stepCounter++;
          const stepNum = this.stepCounter;
          const opaqueId = 'c_' + String(stepNum).padStart(2, '0');

          const parentPlace = placeNode.data('parent') || null;
          const parentLoop = t_loop.data('parent') || null;
          const parentSrc = t_src.data('parent') || null;
          const parentSnk = t_snk.data('parent') || null;

          let parentId = this._findLowestCommonAncestorMultiple([parentPlace, parentLoop, parentSrc, parentSnk]);
          if (!parentId && (parentSrc || parentSnk)) {
            parentId = this._findLowestCommonAncestor(parentSrc, parentSnk);
          }

          const boundaryInArcs = [];
          t_src.incomers('edge').forEach(function(edge) {
            const srcNode = edge.source();
            if (srcNode.id() !== placeNode.id() && srcNode.id() !== t_loop.id()) {
              boundaryInArcs.push({
                edgeId: edge.id(),
                sourceId: srcNode.id(),
                targetId: opaqueId,
                originalTargetId: t_src.id(),
                weight: edge.data('weight') || 1,
                classes: edge.classes().join(' ')
              });
            }
          });

          const boundaryOutArcs = [];
          t_snk.outgoers('edge').forEach(function(edge) {
            const tgtNode = edge.target();
            if (tgtNode.id() !== placeNode.id() && tgtNode.id() !== t_loop.id()) {
              boundaryOutArcs.push({
                edgeId: edge.id(),
                sourceId: opaqueId,
                originalSourceId: t_snk.id(),
                targetId: tgtNode.id(),
                weight: edge.data('weight') || 1,
                classes: edge.classes().join(' ')
              });
            }
          });

          const consumedNodes = [
            { group: 'nodes', data: Object.assign({}, placeNode.data()), classes: placeNode.classes().join(' '), position: Object.assign({}, placeNode.position()) },
            { group: 'nodes', data: Object.assign({}, t_loop.data()), classes: t_loop.classes().join(' '), position: Object.assign({}, t_loop.position()) },
            { group: 'nodes', data: Object.assign({}, t_src.data()), classes: t_src.classes().join(' '), position: Object.assign({}, t_src.position()) },
            { group: 'nodes', data: Object.assign({}, t_snk.data()), classes: t_snk.classes().join(' '), position: Object.assign({}, t_snk.position()) }
          ];

          const consumedInternalEdges = [];
          const consumedNodeIdSet = new Set([placeNode.id(), t_loop.id(), t_src.id(), t_snk.id()]);
          [placeNode, t_loop, t_src, t_snk].forEach(function(n) {
            n.connectedEdges().forEach(function(e) {
              if (consumedNodeIdSet.has(e.source().id()) && consumedNodeIdSet.has(e.target().id())) {
                if (!consumedInternalEdges.some(function(x) { return x.data.id === e.id(); })) {
                  consumedInternalEdges.push({
                    group: 'edges',
                    data: Object.assign({}, e.data()),
                    classes: e.classes().join(' ')
                  });
                }
              }
            });
          });

          const consumedCompounds = [];
          const self = this;
          [parentSrc, parentSnk, parentLoop, parentPlace].forEach(function(pCompId) {
            if (pCompId && pCompId !== parentId && !consumedCompounds.some(function(c) { return c.data.id === pCompId; })) {
              const pNode = self.cy.getElementById(pCompId);
              const remaining = self.cy.nodes().filter(function(n) {
                return n.data('parent') === pCompId && !consumedNodeIdSet.has(n.id());
              });
              if (remaining.length === 0 && pNode.length > 0) {
                consumedCompounds.push({
                  group: 'nodes',
                  data: Object.assign({}, pNode.data()),
                  classes: pNode.classes().join(' '),
                  position: Object.assign({}, pNode.position())
                });
              }
            }
          });

          const loopLabel = t_loop.data('raw_label') || t_loop.data('label') || t_loop.id();
          const rawLabel = `while (${loopLabel})`;

          const consumedSubnet = {
            stepNumber: stepNum,
            opaqueId: opaqueId,
            componentType: 'While',
            omega: omega,
            tau: tau_new,
            consumedPlaceId: placeNode.id(),
            consumedTransIds: [t_src.id(), t_loop.id(), t_snk.id()],
            t_loop_id: t_loop.id(),
            t_src_id: t_src.id(),
            t_snk_id: t_snk.id(),
            parentCompound: parentId,
            consumedCompounds: consumedCompounds,
            nodes: consumedNodes,
            internalEdges: consumedInternalEdges,
            boundaryInArcs: boundaryInArcs,
            boundaryOutArcs: boundaryOutArcs
          };

          consumedCompounds.forEach(function(c) {
            const pNode = self.cy.getElementById(c.data.id);
            if (pNode.inside()) self.cy.remove(pNode);
          });
          [placeNode, t_loop, t_src, t_snk].forEach(function(n) {
            n.connectedEdges().forEach(function(e) {
              if (e.inside()) self.cy.remove(e);
            });
            if (n.inside()) self.cy.remove(n);
          });

          const entryPos = (consumedNodes.find(function(n) { return n.data.id === t_src.id(); }) || {}).position;
          const opaqueNode = this._createOpaqueComponentNode(
            opaqueId,
            opaqueId,
            rawLabel,
            tau_new,
            omega,
            'While',
            parentId,
            consumedSubnet,
            entryPos
          );

          boundaryInArcs.forEach(function(bArc, idx) {
            self.cy.add({
              group: 'edges',
              data: {
                id: `arc_while_in_${opaqueId}_${idx}`,
                source: bArc.sourceId,
                target: opaqueId,
                weight: bArc.weight
              },
              classes: bArc.classes || 'arc'
            });
          });

          boundaryOutArcs.forEach(function(bArc, idx) {
            self.cy.add({
              group: 'edges',
              data: {
                id: `arc_while_out_${opaqueId}_${idx}`,
                source: opaqueId,
                target: bArc.targetId,
                weight: bArc.weight
              },
              classes: bArc.classes || 'arc'
            });
          });

          const isCollapsed = parentId ? Boolean(this.cy.getElementById(parentId).hasClass('collapsed-compound')) : false;
          consumedSubnet.isCompoundCollapsed = isCollapsed;

          return {
            success: true,
            message: `Folded while loop around '${placeNode.data('label') || placeNode.id()}' into '${opaqueId}' (ω=${omega}, τ=${tau_new}).`,
            step: consumedSubnet,
            node: opaqueNode,
            isCompoundCollapsed: isCollapsed
          };
        }

        executeChoiceContraction(placeNode, bundleIndex = 0) {
          const check = this.detectChoiceCandidates(placeNode);
          if (!check.ok) {
            return { success: false, message: check.reason };
          }

          const bundle = check.bundles[bundleIndex || 0];
          const sourcePlace = bundle.sourcePlace || this.cy.getElementById(bundle.sourcePlaceId);
          const targetPlace = bundle.targetPlace || this.cy.getElementById(bundle.targetPlaceId);
          const transitions = bundle.transitions;

          if (!sourcePlace || !targetPlace || sourcePlace.length === 0 || targetPlace.length === 0) {
            return { success: false, message: 'Choice bundle is missing its source or target place.' };
          }

          this.stepCounter++;
          const stepNum = this.stepCounter;
          const opaqueId = 'c_' + String(stepNum).padStart(2, '0');

          let sumTau = 0.0;
          transitions.forEach(function(t) {
            const val = parseFloat(t.data('tau') !== undefined ? t.data('tau') : 1.0);
            sumTau += isNaN(val) ? 1.0 : val;
          });

          const omega = parseFloat((this.cfg.choice * (sumTau * 0.5)).toFixed(2));
          const accumulatedTau = parseFloat((1.5 * sumTau).toFixed(2));

          const transParents = transitions.map(function(t) { return t.data('parent') || null; });
          let parentId = this._findLowestCommonAncestorMultiple(transParents);
          if (!parentId && sourcePlace.data('parent') && targetPlace.data('parent')) {
            parentId = this._findLowestCommonAncestor(sourcePlace.data('parent'), targetPlace.data('parent'));
          }
          if (!parentId && placeNode && placeNode.data && placeNode.data('parent')) {
            parentId = placeNode.data('parent');
          }

          const consumedNodes = transitions.map(function(t) {
            return {
              group: 'nodes',
              data: Object.assign({}, t.data()),
              classes: t.classes().join(' '),
              position: Object.assign({}, t.position())
            };
          });

          const consumedInternalEdges = [];
          transitions.forEach(function(t) {
            const inEdge = t.incomers('edge')[0];
            const outEdge = t.outgoers('edge')[0];
            if (inEdge) {
              consumedInternalEdges.push({
                group: 'edges',
                data: Object.assign({}, inEdge.data()),
                classes: inEdge.classes().join(' ')
              });
            }
            if (outEdge) {
              consumedInternalEdges.push({
                group: 'edges',
                data: Object.assign({}, outEdge.data()),
                classes: outEdge.classes().join(' ')
              });
            }
          });

          const transLabels = transitions.map(function(t) {
            return t.data('raw_label') || t.data('label') || t.id();
          }).join(' ⊕ ');

          const consumedSubnet = {
            stepNumber: stepNum,
            opaqueId: opaqueId,
            componentType: 'Choice',
            omega: omega,
            tau: accumulatedTau,
            consumedPlaceId: null,
            sourcePlaceId: placeNode.id(),
            targetPlaceId: targetPlace.id(),
            consumedTransIds: transitions.map(function(t) { return t.id(); }),
            parentCompound: parentId,
            nodes: consumedNodes,
            internalEdges: consumedInternalEdges,
            boundaryInArcs: [],
            boundaryOutArcs: []
          };

          const self = this;
          transitions.forEach(function(t) {
            t.connectedEdges().forEach(function(e) {
              if (e.inside()) self.cy.remove(e);
            });
            if (t.inside()) self.cy.remove(t);
          });

          const opaqueNode = this._createOpaqueComponentNode(
            opaqueId, opaqueId, transLabels, accumulatedTau, omega, 'Choice', parentId, consumedSubnet
          );

          this.cy.add({
            group: 'edges',
            data: {
              id: `arc_in_${opaqueId}`,
              source: sourcePlace.id(),
              target: opaqueId,
              weight: 1
            },
            classes: 'arc'
          });

          this.cy.add({
            group: 'edges',
            data: {
              id: `arc_out_${opaqueId}`,
              source: opaqueId,
              target: targetPlace.id(),
              weight: 1
            },
            classes: 'arc'
          });

          const isCollapsed = parentId ? Boolean(this.cy.getElementById(parentId).hasClass('collapsed-compound')) : false;
          consumedSubnet.isCompoundCollapsed = isCollapsed;

          return {
            success: true,
            message: `Folded choice transitions [${transLabels}] into '${opaqueId}' (ω=${omega}, τ=${accumulatedTau}).`,
            step: consumedSubnet,
            node: opaqueNode,
            isCompoundCollapsed: isCollapsed
          };
        }

        _pruneConsumedCompounds(consumedNodeIdSet, parentCandidateIds, targetParentId) {
          const consumedCompounds = [];
          const self = this;
          const seen = new Set();
          const idSet = consumedNodeIdSet instanceof Set ? consumedNodeIdSet : new Set(consumedNodeIdSet);

          parentCandidateIds.forEach(function(pCompId) {
            if (pCompId && pCompId !== targetParentId && !seen.has(pCompId)) {
              seen.add(pCompId);
              const pNode = self.cy.getElementById(pCompId);
              if (pNode && pNode.length > 0) {
                const remaining = self.cy.nodes().filter(function(n) {
                  return n.data('parent') === pCompId && !idSet.has(n.id());
                });
                if (remaining.length === 0) {
                  consumedCompounds.push({
                    group: 'nodes',
                    data: Object.assign({}, pNode.data()),
                    classes: pNode.classes().join(' '),
                    position: Object.assign({}, pNode.position())
                  });
                }
              }
            }
          });
          return consumedCompounds;
        }

        _getSESEFunctionBoundaryIssue(nodesSet, allowedPartialParentIds) {
          const self = this;
          const allowedPartials = allowedPartialParentIds instanceof Set ? allowedPartialParentIds : new Set();
          const compoundChildrenCount = new Map();
          const compoundInternalCount = new Map();

          for (const nid of nodesSet) {
            const node = this.cy.getElementById(nid);
            if (!node || node.length === 0) continue;
            const parentId = node.data('parent') || null;
            if (parentId) {
              if (!compoundChildrenCount.has(parentId)) {
                const totalChildren = this.cy.nodes().filter(function(n) {
                  return n.data('parent') === parentId;
                }).length;
                compoundChildrenCount.set(parentId, totalChildren);
                compoundInternalCount.set(parentId, 0);
              }
              compoundInternalCount.set(parentId, compoundInternalCount.get(parentId) + 1);
            }
          }

          for (const [parentId, internalCount] of compoundInternalCount.entries()) {
            const totalCount = compoundChildrenCount.get(parentId);
            if (internalCount < totalCount) {
              if (!allowedPartials.has(parentId) && !self.isFunctionFoldedIntoSingleComponent(parentId)) {
                return `candidate partially consumes protected nested function '${parentId}' (${internalCount} of ${totalCount} direct children).`;
              }
            }
          }
          return null;
        }

        _getFunctionScopeCandidateIssue(candidate, scopeId, placeBoundaries) {
          const scope = this.cy.getElementById(scopeId);
          if (!scope || scope.length === 0 || !scope.hasClass('compound')) {
            return `selected function scope '${scopeId}' no longer exists.`;
          }
          const parentId = scope.data('parent') || null;
          const boundaryIds = placeBoundaries
            ? new Set([candidate.sourceId, candidate.sinkId])
            : new Set();
          let hasOwnedInteriorPlace = false;
          for (const nodeId of candidate.nodes) {
            const node = this.cy.getElementById(nodeId);
            if (!node || node.length === 0) return `candidate node '${nodeId}' no longer exists.`;
            const owned = this._getNodeAncestors(nodeId).includes(scopeId);
            if (!owned) {
              if (!boundaryIds.has(nodeId) || !node.hasClass('place') || (node.data('parent') || null) !== parentId) {
                return `candidate includes out-of-scope node '${nodeId}' that is not a direct caller boundary place.`;
              }
              continue;
            }
            if (node.hasClass('place') && !boundaryIds.has(nodeId)) hasOwnedInteriorPlace = true;
          }
          if (!hasOwnedInteriorPlace) {
            return 'candidate contains no function-owned interior place to fold.';
          }
          candidate.scopeId = scopeId;
          candidate.triggerId = Array.from(candidate.nodes).find((nodeId) => {
            if (boundaryIds.has(nodeId) || !this._getNodeAncestors(nodeId).includes(scopeId)) return false;
            const node = this.cy.getElementById(nodeId);
            return node && node.length > 0 && node.hasClass('place');
          });
          return candidate.triggerId
            ? null
            : 'candidate has no function-owned interior place that can serve as a fold trigger.';
        }

        _getFunctionFoldReachabilityNodeIds(scopeId) {
          const scope = this.cy.getElementById(scopeId);
          if (!scope || scope.length === 0 || !scope.hasClass('compound')) return new Set();
          const parentId = scope.data('parent') || null;
          const allowed = new Set();
          this.cy.nodes().forEach((node) => {
            if (!node.hasClass('place') && !node.hasClass('transition')) return;
            const isFunctionOwned = this._getNodeAncestors(node.id()).includes(scopeId);
            const isDirectCallerPlace = node.hasClass('place') && (node.data('parent') || null) === parentId;
            if (isFunctionOwned || isDirectCallerPlace) allowed.add(node.id());
          });
          return allowed;
        }

        _getFunctionScopeExternalExitPlaces(scopeId) {
          const scope = this.cy.getElementById(scopeId);
          if (!scope || scope.length === 0 || !scope.hasClass('compound')) return [];
          const ownedIds = new Set(scope.descendants().filter(function(node) {
            return node.hasClass('place') || node.hasClass('transition');
          }).map(function(node) { return node.id(); }));
          const exits = new Map();
          this.cy.edges().forEach(function(edge) {
            const source = edge.source();
            const target = edge.target();
            if (!ownedIds.has(source.id()) || !target.hasClass('place') || ownedIds.has(target.id())) return;
            exits.set(target.id(), target);
          });
          return Array.from(exits.values()).sort(function(left, right) {
            return left.id().localeCompare(right.id());
          });
        }

        _getFunctionScopeMultipleExitReason(scope) {
          const exits = this._getFunctionScopeExternalExitPlaces(scope.id());
          if (exits.length < 2) return null;
          const parentId = scope.data('parent') || null;
          const continuationKind = exits.every(function(place) {
            return (place.data('parent') || null) === parentId;
          }) ? 'caller' : 'external';
          const name = scope.data('function_name') || scope.data('label') || scope.id();
          const continuations = exits.map(function(place) {
            const label = place.data('label') || place.id();
            return `${label} (${place.id()})`;
          }).join(', ');
          return `Function '${name}' has multiple ${continuationKind} continuations (${continuations}); no single-exit SESE region can safely consume this interface.`;
        }

        _getConsumedInteriorIssue(candidate, allowExceptionOwners = false) {
          const candidateNodeIds = candidate.nodes;
          for (const nodeId of candidateNodeIds) {
            const node = this.cy.getElementById(nodeId);
            if (!node || node.length === 0) {
              return { reason: `candidate node '${nodeId}' no longer exists.` };
            }
            const metadata = node.data('metadata') || {};
            const isExceptionAlternative = node.data('exception_alternative') === true || metadata.exception_alternative === true;
            if (isExceptionAlternative || (!allowExceptionOwners && this._isProtectedExceptionTransition(node)))
              return { reason: `candidate contains exception outcome '${nodeId}' requiring preservation.` };
            if (nodeId === candidate.sourceId || nodeId === candidate.sinkId) continue;
            const crossingEdge = node.connectedEdges().filter(function(edge) {
              return !candidateNodeIds.has(edge.source().id()) || !candidateNodeIds.has(edge.target().id());
            })[0];
            if (crossingEdge) {
              const externalNodeId = candidateNodeIds.has(crossingEdge.source().id())
                ? crossingEdge.target().id()
                : crossingEdge.source().id();
              return {
                interiorNodeId: nodeId,
                externalNodeId: externalNodeId
              };
            }
          }
          return null;
        }

        _recordRejectionReason(rejectionReasons, reason) {
          if (Array.isArray(rejectionReasons) && rejectionReasons.length === 0) {
            rejectionReasons.push(reason);
          }
        }

        _discoverSESESubnets(options) {
          const boundaryElements = this.cy.nodes(options.boundarySelector);
          const boundaryIds = boundaryElements.map(function(n) { return n.id(); });
          boundaryIds.sort();

          const candidates = [];
          const hasScopedStateMachineBoundaries = options.scopeId &&
            options.boundarySelector === '.place' &&
            options.componentType === 'StateMachine';
          const allowedScopeNodeIds = hasScopedStateMachineBoundaries
            ? this._getFunctionFoldReachabilityNodeIds(options.scopeId)
            : null;
          const seseCandidates = hasScopedStateMachineBoundaries
            ? this.sese.findAllScopedSESECandidates(boundaryIds, allowedScopeNodeIds, 2, options.allowExceptionOwners === true)
            : this.sese.findAllSESECandidates(boundaryIds, 2, options.allowExceptionOwners === true);
          const self = this;

          seseCandidates.forEach(function(cand) {
            if (hasScopedStateMachineBoundaries) {
              const issue = self._getConsumedInteriorIssue(cand, options.allowExceptionOwners === true);
              if (issue) {
                const reason = issue.interiorNodeId
                  ? `state-machine candidate '${cand.sourceId}' → '${cand.sinkId}' was skipped because interior node '${issue.interiorNodeId}' has an edge to '${issue.externalNodeId}' outside the candidate.`
                  : issue.reason;
                self._recordRejectionReason(options.rejectionReasons, reason);
                return;
              }
            }
            const consumedForScope = options.boundarySelector === '.place'
              ? new Set(Array.from(cand.nodes).filter(function(nodeId) {
                  return nodeId !== cand.sourceId && nodeId !== cand.sinkId;
                }))
              : cand.nodes;
            if (options.scopeId) {
              const scopeIssue = self._getFunctionScopeCandidateIssue(
                cand,
                options.scopeId,
                options.boundarySelector === '.place'
              );
              if (scopeIssue) {
                self._recordRejectionReason(options.rejectionReasons, scopeIssue);
                return;
              }
            }
            let valid = true;
            for (const nid of cand.nodes) {
              const node = self.cy.getElementById(nid);
              if (!node || node.length === 0) {
                valid = false;
                self._recordRejectionReason(options.rejectionReasons, `candidate node '${nid}' no longer exists.`);
                break;
              }
              const metadata = node.data('metadata') || {};
              const isExceptionAlternative = node.data('exception_alternative') === true || metadata.exception_alternative === true;
              if (isExceptionAlternative || (!options.allowExceptionOwners && self._isProtectedExceptionTransition(node))) {
                valid = false;
                self._recordRejectionReason(options.rejectionReasons, `candidate contains exception outcome '${nid}' requiring preservation.`);
                break;
              }
              if (options.validateNode) {
                const nodeIssue = options.validateNode(node, cand);
                if (nodeIssue) {
                  valid = false;
                  self._recordRejectionReason(options.rejectionReasons, nodeIssue);
                  break;
                }
              }
            }
            if (!valid) return;

            if (options.validateSubnet) {
              const subnetIssue = options.validateSubnet(cand);
              if (subnetIssue) {
                self._recordRejectionReason(options.rejectionReasons, subnetIssue);
                return;
              }
            }

            const allowedPartialParents = options.scopeId ? new Set([options.scopeId]) : null;
            const boundaryIssue = self._getSESEFunctionBoundaryIssue(
              options.scopeId ? consumedForScope : cand.nodes,
              allowedPartialParents
            );
            if (boundaryIssue) {
              self._recordRejectionReason(options.rejectionReasons, boundaryIssue);
              return;
            }

            const compTrans = [];
            cand.nodes.forEach(function(nid) {
              const n = self.cy.getElementById(nid);
              if (n && n.length > 0 && n.hasClass('transition')) {
                compTrans.push(n);
              }
            });

            const tauSum = compTrans.reduce(function(sum, t) {
              const tau = parseFloat(t.data('tau'));
              return sum + (isNaN(tau) ? 1.0 : tau);
            }, 0.0);

            const multData = options.calculateMultiplier(cand, compTrans);
            const tauNew = parseFloat((compTrans.reduce(function(sum, t) {
              const tau = parseFloat(t.data('tau'));
              const tVal = isNaN(tau) ? 1.0 : tau;
              return sum + multData.multiplier * tVal;
            }, 0.0) * multData.symmetryProduct).toFixed(2));
            const omega = parseFloat((tauNew - tauSum).toFixed(2));

            const candidateObj = Object.assign({
              componentType: options.componentType,
              sourceId: cand.sourceId,
              sinkId: cand.sinkId,
              nodes: cand.nodes,
              compTrans: compTrans,
              tauSum: tauSum,
              tauNew: tauNew,
              omega: omega
            }, multData.extraProperties || {});

            if (options.scopeId) {
              candidateObj.scopeId = options.scopeId;
              candidateObj.triggerId = cand.triggerId;
            }
            candidates.push(candidateObj);
          });

          candidates.sort(function(a, b) {
            const sizeDiff = options.sortMinimal
              ? a.nodes.size - b.nodes.size
              : b.nodes.size - a.nodes.size;
            if (sizeDiff !== 0) {
              return sizeDiff;
            }
            if (a.sourceId !== b.sourceId) {
              return a.sourceId.localeCompare(b.sourceId);
            }
            return a.sinkId.localeCompare(b.sinkId);
          });

          return options.filterMaximal ? this._filterMaximalCandidates(candidates) : candidates;
        }

        // Detects SESE Subnets for structural folding (Marked Graph or State Machine).
        // Internal places must have initial_tokens === 0 to preserve workflow net
        // token conservation during live SESE structural folding.
        _getTokenBearingPlaceIssue(node, cand, componentType, interiorOnly) {
          if (!node.hasClass('place')) return null;
          const isBoundary = node.id() === cand.sourceId || node.id() === cand.sinkId;
          if (interiorOnly && isBoundary) return null;
          if (parseInt(node.data('initial_tokens') || 0, 10) > 0) {
            return `${componentType} candidate contains token-bearing ${interiorOnly ? 'interior ' : ''}place '${node.id()}'.`;
          }
          return null;
        }

        _detectSESESubnetCandidates(isMarkedGraph, scopeId = null, rejectionReasons = null, allowExceptionOwners = false) {
          const self = this;
          return this._discoverSESESubnets({
            boundarySelector: isMarkedGraph ? '.transition' : '.place',
            componentType: isMarkedGraph ? 'MarkedGraph' : 'StateMachine',
            scopeId: scopeId,
            rejectionReasons: rejectionReasons,
            allowExceptionOwners: allowExceptionOwners,
            filterMaximal: false,
            validateNode: function(node, cand) {
              if (isMarkedGraph) {
                if (node.hasClass('place')) {
                  if (node.incomers('edge').length !== 1 || node.outgoers('edge').length !== 1) {
                    return `marked-graph candidate has place '${node.id()}' without exactly one incoming and one outgoing arc.`;
                  }
                  return self._getTokenBearingPlaceIssue(node, cand, 'marked-graph', false);
                }
              } else {
                if (node.hasClass('transition')) {
                  if (node.incomers('edge').length !== 1 || node.outgoers('edge').length !== 1) {
                    return `state-machine candidate has transition '${node.id()}' without exactly one incoming and one outgoing arc.`;
                  }
                } else if (node.hasClass('place')) {
                  return self._getTokenBearingPlaceIssue(node, cand, 'state-machine', true);
                }
              }
              return null;
            },
            calculateMultiplier: function(cand, compTrans) {
              const diff = self.sese.calculateSymmetryMultiplier(cand.nodes, null, false);
              const multiplier = isMarkedGraph
                ? (self.cfg.marked_graph !== undefined ? self.cfg.marked_graph : 2.0)
                : (self.cfg.state_machine !== undefined ? self.cfg.state_machine : 2.0);
              return {
                multiplier: multiplier,
                symmetryProduct: diff,
                extraProperties: { diff: diff }
              };
            }
          });
        }

        detectMarkedGraphs(scopeId = null, rejectionReasons = null, allowExceptionOwners = false) {
          return this._detectSESESubnetCandidates(true, scopeId, rejectionReasons, allowExceptionOwners);
        }

        detectStateMachines(scopeId = null, rejectionReasons = null, allowExceptionOwners = false) {
          return this._detectSESESubnetCandidates(false, scopeId, rejectionReasons, allowExceptionOwners);
        }

        detectWellStructured(scopeId = null, rejectionReasons = null, allowExceptionOwners = false) {
          const self = this;
          return this._discoverSESESubnets({
            boundarySelector: '.place',
            componentType: 'WellStructured',
            scopeId: scopeId,
            rejectionReasons: rejectionReasons,
            allowExceptionOwners: allowExceptionOwners,
            filterMaximal: true,
            validateNode: function(node, cand) {
              return self._getTokenBearingPlaceIssue(node, cand, 'well-structured', true);
            },
            validateSubnet: function(cand) {
              for (const nid of cand.nodes) {
                if (nid !== cand.sinkId) {
                  const node = self.cy.getElementById(nid);
                  if (node && node.hasClass('place')) {
                    const outEdges = node.outgoers('edge');
                    for (let i = 0; i < outEdges.length; i++) {
                      const tNode = outEdges[i].target();
                      if (!tNode || !tNode.hasClass('transition')) continue;
                      const tid = tNode.id();

                      if (node.outgoers('edge').length > 1 && tNode.incomers('edge').length > 1) {
                        return `well-structured candidate has a PT handle between place '${nid}' and transition '${tid}'.`;
                      }
                      if (node.incomers('edge').length > 1 && tNode.incomers('edge').length > 1) {
                        return `well-structured candidate has a TP handle at place '${nid}' and transition '${tid}'.`;
                      }
                      if (self.sese.forwardReachability(tid, cand.sinkId).has(nid)) {
                        return `well-structured candidate contains a cycle through place '${nid}' and transition '${tid}'.`;
                      }
                    }
                  }
                }
              }
              return null;
            },
            calculateMultiplier: function(cand, compTrans) {
              const sym = self.sese.calculateSubnetSymmetry(cand.nodes, false);
              const multiplier = (self.cfg.well_structured !== undefined ? self.cfg.well_structured : 2.0);
              return {
                multiplier: multiplier,
                symmetryProduct: sym.diffP * sym.diffT,
                extraProperties: {
                  diffP: sym.diffP,
                  diffT: sym.diffT
                }
              };
            }
          });
        }

        _calculateUnstructuredOmega(nodeIds, compTrans) {
          const nodeSet = nodeIds instanceof Set ? nodeIds : new Set(nodeIds);
          let arcCount = 0;
          this.cy.edges().forEach(function(e) {
            if (nodeSet.has(e.source().id()) && nodeSet.has(e.target().id())) {
              arcCount++;
            }
          });
          const nodeCount = nodeSet.size;
          let weight = 5 * (Math.abs(arcCount - nodeCount) + 1);
          if (this.cfg.unstructured !== undefined && this.cfg.unstructured !== 7.0) {
            weight = (this.cfg.unstructured / 7.0) * weight;
          }
          const sym = this.sese.calculateSubnetSymmetry(nodeSet, false);
          const diffP = sym.diffP;
          const diffT = sym.diffT;
          const symmetryProduct = diffP * diffT;

          const tauSum = compTrans.reduce(function(sum, t) {
            const tau = parseFloat(t.data('tau'));
            return sum + (isNaN(tau) ? 1.0 : tau);
          }, 0.0);

          const tauNew = parseFloat((compTrans.reduce(function(sum, t) {
            const tau = parseFloat(t.data('tau'));
            const tVal = isNaN(tau) ? 1.0 : tau;
            return sum + weight * tVal;
          }, 0.0) * symmetryProduct).toFixed(2));
          const omega = parseFloat((tauNew - tauSum).toFixed(2));

          return {
            multiplier: weight,
            symmetryProduct: symmetryProduct,
            diffP: diffP,
            diffT: diffT,
            arcCount: arcCount,
            nodeCount: nodeCount,
            weight: weight,
            tauSum: tauSum,
            tauNew: tauNew,
            omega: omega
          };
        }

        _getUnstructuredCandidateIssue(candidate, requireWholeNet = false, allowExceptionOwners = false) {
          if (!candidate || !candidate.nodes || !candidate.sourceId || !candidate.sinkId) {
            return 'Unstructured candidate is missing its node set or boundary places.';
          }
          const nodeIds = candidate.nodes instanceof Set
            ? new Set(candidate.nodes)
            : new Set(Array.isArray(candidate.nodes) ? candidate.nodes : []);
          if (!nodeIds.has(candidate.sourceId) || !nodeIds.has(candidate.sinkId)) {
            return 'Unstructured candidate boundaries must belong to the candidate subnet.';
          }
          if (candidate.sourceId === candidate.sinkId) {
            return 'Unstructured candidate requires distinct source and sink places.';
          }
          const source = this.cy.getElementById(candidate.sourceId);
          const sink = this.cy.getElementById(candidate.sinkId);
          if (!source || source.length === 0 || !source.hasClass('place') ||
              !sink || sink.length === 0 || !sink.hasClass('place')) {
            return 'Unstructured candidate boundaries must be existing places.';
          }

          const allNodeIds = new Set(this.cy.nodes().filter(function(node) {
            return node.hasClass('place') || node.hasClass('transition');
          }).map(function(node) { return node.id(); }));
          if (requireWholeNet && (nodeIds.size !== allNodeIds.size ||
              Array.from(allNodeIds).some(function(id) { return !nodeIds.has(id); }))) {
            return 'Whole-net Unstructured fallback must include every graph node.';
          }

          for (const id of nodeIds) {
            const node = this.cy.getElementById(id);
            if (!node || node.length === 0 || !allNodeIds.has(id)) {
              return `Unstructured candidate node '${id}' no longer exists.`;
            }
            if (!node.hasClass('place') && !node.hasClass('transition')) {
              return `Unstructured candidate node '${id}' is not a Petri net place or transition.`;
            }
            const metadata = node.data('metadata') || {};
            const isExceptionAlternative = node.data('exception_alternative') === true || metadata.exception_alternative === true;
            if (isExceptionAlternative || (!allowExceptionOwners && this._isProtectedExceptionTransition(node)))
              return `Unstructured candidate contains exception outcome '${id}' requiring preservation.`;
            if (id !== candidate.sourceId && id !== candidate.sinkId) {
              if (node.hasClass('place') && parseInt(node.data('initial_tokens') || 0, 10) > 0) {
                return `Unstructured candidate contains token-bearing interior place '${id}'.`;
              }
            }
          }

          const adjacency = new Map();
          const reverse = new Map();
          const isExceptionAlternative = function(node) {
            if (!node || !node.hasClass('transition')) return false;
            const metadata = node.data('metadata') || {};
            return node.data('exception_alternative') === true || metadata.exception_alternative === true;
          };
          nodeIds.forEach(function(id) {
            adjacency.set(id, []);
            reverse.set(id, []);
          });
          for (const edge of this.cy.edges()) {
            const from = edge.source().id();
            const to = edge.target().id();
            if (allowExceptionOwners &&
                (isExceptionAlternative(edge.source()) || isExceptionAlternative(edge.target()))) {
              continue;
            }
            const fromInside = nodeIds.has(from);
            const toInside = nodeIds.has(to);
            if (fromInside && toInside) {
              const weight = edge.data('weight') === undefined ? 1 : Number(edge.data('weight'));
              if (!Number.isFinite(weight) || weight !== 1) {
                return `Unstructured candidate cannot safely rewire non-unit arc '${edge.id()}'.`;
              }
              adjacency.get(from).push(to);
              reverse.get(to).push(from);
            } else if (fromInside && !toInside && from !== candidate.sinkId) {
              return `Unstructured candidate has a crossing outgoing interface at '${from}'.`;
            } else if (!fromInside && toInside && to !== candidate.sourceId) {
              return `Unstructured candidate has a crossing incoming interface at '${to}'.`;
            }
          }

          function reachable(startId, graph) {
            const reached = new Set([startId]);
            const queue = [startId];
            for (let index = 0; index < queue.length; index++) {
              (graph.get(queue[index]) || []).forEach(function(nextId) {
                if (!reached.has(nextId)) {
                  reached.add(nextId);
                  queue.push(nextId);
                }
              });
            }
            return reached;
          }
          const fromSource = reachable(candidate.sourceId, adjacency);
          const toSink = reachable(candidate.sinkId, reverse);
          for (const id of nodeIds) {
            if (!fromSource.has(id) || !toSink.has(id)) {
              return `Unstructured candidate node '${id}' is not on a complete source-to-sink path.`;
            }
          }

          if (requireWholeNet) {
            const sources = this.cy.nodes('.place').filter(function(place) {
              return place.incomers('edge').length === 0;
            });
            const sinks = this.cy.nodes('.place').filter(function(place) {
              return place.outgoers('edge').length === 0;
            });
            if (sources.length !== 1 || sinks.length !== 1 ||
                sources[0].id() !== candidate.sourceId || sinks[0].id() !== candidate.sinkId) {
              return 'Whole-net Unstructured fallback requires one distinct structural source and sink place.';
            }
          }
          return null;
        }

        detectUnstructured(scopeId = null, rejectionReasons = null, allowExceptionOwners = false) {
          const self = this;
          const knotCandidates = this._discoverSESESubnets({
            boundarySelector: '.place',
            componentType: 'Unstructured',
            scopeId: scopeId,
            rejectionReasons: rejectionReasons,
            allowExceptionOwners: allowExceptionOwners,
            filterMaximal: false,
            sortMinimal: true,
            validateNode: function(node, cand) {
              return self._getTokenBearingPlaceIssue(node, cand, 'unstructured', true);
            },
            validateSubnet: function(cand) {
              return self._getUnstructuredCandidateIssue(cand, false, allowExceptionOwners);
            },
            calculateMultiplier: function(cand, compTrans) {
              const calc = self._calculateUnstructuredOmega(cand.nodes, compTrans);
              return {
                multiplier: calc.multiplier,
                symmetryProduct: calc.symmetryProduct,
                extraProperties: {
                  diffP: calc.diffP,
                  diffT: calc.diffT,
                  arcCount: calc.arcCount,
                  nodeCount: calc.nodeCount,
                  weight: calc.weight
                }
              };
            }
          });

          if (knotCandidates.length > 0) {
            return [knotCandidates[0]];
          }

          if (scopeId || allowExceptionOwners) return [];

          // Global fallback is limited to a justified single-source/single-sink workflow net.
          const transNodes = this.cy.nodes('.transition');
          if (transNodes.length <= 1) {
            return [];
          }

          const placeNodes = this.cy.nodes('.place');
          if (placeNodes.length === 0) {
            return [];
          }

          const sourceCandidates = placeNodes.filter(function(p) { return p.incomers('edge').length === 0; });
          const sinkCandidates = placeNodes.filter(function(p) { return p.outgoers('edge').length === 0; });
          if (sourceCandidates.length !== 1 || sinkCandidates.length !== 1 ||
              sourceCandidates[0].id() === sinkCandidates[0].id()) {
            const reason = 'Whole-net Unstructured fallback requires one distinct structural source and sink place.';
            this._recordRejectionReason(rejectionReasons, reason);
            return [];
          }
          const p_src = sourceCandidates[0];
          const p_snk = sinkCandidates[0];

          const allNodeIds = new Set();
          placeNodes.forEach(function(p) { allNodeIds.add(p.id()); });
          transNodes.forEach(function(t) { allNodeIds.add(t.id()); });

          const compTrans = transNodes.toArray();
          const calc = this._calculateUnstructuredOmega(allNodeIds, compTrans);

          const fallback = {
            componentType: 'Unstructured',
            sourceId: p_src.id(),
            sinkId: p_snk.id(),
            nodes: allNodeIds,
            compTrans: compTrans,
            diffP: calc.diffP,
            diffT: calc.diffT,
            arcCount: calc.arcCount,
            nodeCount: calc.nodeCount,
            weight: calc.weight,
            tauSum: calc.tauSum,
            tauNew: calc.tauNew,
            omega: calc.omega,
            isGlobalFallback: true
          };
          const fallbackIssue = this._getUnstructuredCandidateIssue(fallback, true);
          if (fallbackIssue) {
            this._recordRejectionReason(rejectionReasons, fallbackIssue);
            return [];
          }

          return [fallback];
        }

        // ProM selects maximal SESE components per Lassen Def. 18
        _filterMaximalCandidates(candidates) {
          const maximalCandidates = [];
          for (let i = 0; i < candidates.length; i++) {
            const c = candidates[i];
            let isSubset = false;
            for (let j = 0; j < maximalCandidates.length; j++) {
              const m = maximalCandidates[j];
              let allInM = true;
              for (const nid of c.nodes) {
                if (!m.nodes.has(nid)) {
                  allInM = false;
                  break;
                }
              }
              if (allInM) {
                isSubset = true;
                break;
              }
            }
            if (!isSubset) {
              maximalCandidates.push(c);
            }
          }
          return maximalCandidates;
        }

        _findCandidateForNode(candidates, nodeOrSrc, snk = null) {
          if (!nodeOrSrc) return null;
          if (nodeOrSrc.sourceId && nodeOrSrc.sinkId && nodeOrSrc.nodes) {
            return nodeOrSrc;
          }
          const srcId = typeof nodeOrSrc === 'string' ? nodeOrSrc : (nodeOrSrc.id ? nodeOrSrc.id() : null);
          const snkId = snk ? (typeof snk === 'string' ? snk : (snk.id ? snk.id() : null)) : null;

          if (srcId && snkId) {
            return candidates.find(function(c) {
              return c.sourceId === srcId && c.sinkId === snkId;
            }) || null;
          }
          if (srcId) {
            return candidates.find(function(c) {
              return c.sourceId === srcId || c.sinkId === srcId || c.triggerId === srcId;
            }) || null;
          }
          return null;
        }

        _executeSESEReduction(candidate, boundaryConfigFn) {
          let stepNum = this.stepCounter + 1;
          if (candidate.exceptionOutcomes) {
            const existingIds = new Set(this.cy.elements().map(element => element.id()));
            const collides = value => {
              const count = candidate.exceptionOutcomes.destinations.length;
              return [value, ...Array.from({ length: count }, (_, index) => value + (index ? '__exception_' + index : '__exception')),
                ...Array.from({ length: 2 + 2 * count }, (_, index) => value + '__outcome_' + index)]
                .some(id => existingIds.has(id));
            };
            while (collides('c_' + String(stepNum).padStart(2, '0'))) stepNum++;
          }
          this.stepCounter = stepNum;
          const opaqueId = 'c_' + String(stepNum).padStart(2, '0');

          const config = boundaryConfigFn(candidate, opaqueId);
          const exceptionOutcomes = candidate.exceptionOutcomes || null;
          const alternativeIds = new Set(exceptionOutcomes ? exceptionOutcomes.alternatives.map(node => node.id()) : []);
          const consumedNodeIds = new Set(config.consumedNodeIds);
          alternativeIds.forEach(id => consumedNodeIds.add(id));

          const consumedNodes = [];
          consumedNodeIds.forEach(function(nid) {
            const n = this.cy.getElementById(nid);
            if (n && n.length > 0) {
              consumedNodes.push({
                group: 'nodes',
                data: Object.assign({}, n.data()),
                classes: n.classes().join(' '),
                position: Object.assign({}, n.position())
              });
            }
          }, this);

          const consumedInternalEdges = [];
          config.consumedNodeIds.forEach(function(nid) {
            const n = this.cy.getElementById(nid);
            if (n && n.length > 0) {
              n.connectedEdges().forEach(function(e) {
                if (config.isInternalEdge(e) && !alternativeIds.has(e.source().id()) && !alternativeIds.has(e.target().id())) {
                  if (!consumedInternalEdges.some(function(x) { return x.data.id === e.id(); })) {
                    consumedInternalEdges.push({
                      group: 'edges',
                      data: Object.assign({}, e.data()),
                      classes: e.classes().join(' ')
                    });
                  }
                }
              });
            }
          }, this);

          const consumedCompounds = this._pruneConsumedCompounds(
            consumedNodeIds,
            config.parentCandidateIds,
            config.parentId
          );

          const consumedSubnet = {
            stepNumber: stepNum,
            opaqueId: opaqueId,
            componentType: candidate.componentType,
            omega: candidate.omega,
            tau: candidate.tauNew,
            sourceId: candidate.sourceId,
            sinkId: candidate.sinkId,
            consumedNodeIds: Array.from(consumedNodeIds),
            consumedTransIds: Array.from(candidate.compTrans || []).map(node => node.id()),
            parentCompound: config.parentId,
            consumedCompounds: consumedCompounds,
            nodes: consumedNodes,
            internalEdges: consumedInternalEdges,
            boundaryInArcs: config.boundaryInArcs,
            boundaryOutArcs: config.boundaryOutArcs
          };

          if (exceptionOutcomes) {
            const destinations = exceptionOutcomes.destinations;
            const summaries = destinations.map((destination, index) => ({
              summaryId: opaqueId + (index ? '__exception_' + index : '__exception'),
              destinationId: destination.id()
            }));
            const outcomeEdges = exceptionOutcomes.alternatives.flatMap(node => node.connectedEdges().jsons()
              .map(edge => JSON.parse(JSON.stringify(edge))));
            consumedSubnet.outcomeRestore = {
              version: 5,
              summaries,
              entryId: exceptionOutcomes.entryId,
              exitId: exceptionOutcomes.exitId,
              edges: outcomeEdges
            };
          }

          const self = this;
          consumedCompounds.forEach(function(c) {
            const pNode = self.cy.getElementById(c.data.id);
            if (pNode.inside()) self.cy.remove(pNode);
          });
          consumedNodeIds.forEach(function(nid) {
            const n = self.cy.getElementById(nid);
            if (n && n.inside()) {
              n.connectedEdges().forEach(function(e) {
                if (e.inside()) self.cy.remove(e);
              });
              self.cy.remove(n);
            }
          });

          const entryPos = config.entryPos || (consumedNodes.find(function(n) { return n.data.id === candidate.sourceId; }) || consumedNodes[0] || {}).position;
          const opaqueNode = this._createOpaqueComponentNode({
            opaqueId: opaqueId,
            label: opaqueId,
            rawLabel: config.rawLabel,
            tau: candidate.tauNew,
            omega: candidate.omega,
            componentType: candidate.componentType,
            parentId: config.parentId,
            consumedSubnet: consumedSubnet,
            position: entryPos
          });

          if (!exceptionOutcomes && typeof config.addBoundaryArcs === 'function') {
            config.addBoundaryArcs(opaqueId, self.cy);
          }

          if (exceptionOutcomes) {
            const restore = consumedSubnet.outcomeRestore;
            restore.summaries.forEach((item, index) => {
              const summaryData = { id: item.summaryId, label: 'exception', fillcolor: '#ffffff', tau: 0,
                metadata: { exception_alternative: true, exception_alternative_of: opaqueId } };
              if (config.parentId) summaryData.parent = config.parentId;
              self.cy.add({ group: 'nodes', data: summaryData, classes: 'transition',
                position: { x: opaqueNode.position('x') + 40, y: opaqueNode.position('y') + index * 40 } });
            });
            [[restore.entryId, opaqueId], [opaqueId, restore.exitId],
              ...restore.summaries.flatMap(item => [[restore.entryId, item.summaryId], [item.summaryId, item.destinationId]])]
              .forEach((pair, index) => self.cy.add({ group: 'edges', data: {
                id: opaqueId + '__outcome_' + index, source: pair[0], target: pair[1], weight: 1
              }, classes: 'arc' }));
          }

          const isCollapsed = config.parentId ? Boolean(this.cy.getElementById(config.parentId).hasClass('collapsed-compound')) : false;
          consumedSubnet.isCompoundCollapsed = isCollapsed;

          return {
            success: true,
            message: `Folded ${candidate.componentType} (${config.rawSrc}..${config.rawSnk}) into '${opaqueId}' (ω=${candidate.omega}, τ=${candidate.tauNew}).`,
            step: consumedSubnet,
            node: opaqueNode,
            isCompoundCollapsed: isCollapsed,
            exceptionOutcomes: Boolean(exceptionOutcomes),
            preserveViewport: Boolean(exceptionOutcomes)
          };
        }

        executeMarkedGraphContraction(nodeOrSrc, snk = null, scopeId = null) {
          const candidates = scopeId
            ? (this.getActiveStructuralCandidates(scopeId).marked_graph || [])
            : this.detectMarkedGraphs();
          const cand = this._findCandidateForNode(candidates, nodeOrSrc, snk);
          if (!cand) {
            return { success: false, message: "No eligible Marked Graph candidate found for the specified node." };
          }

          const t_src = this.cy.getElementById(cand.sourceId);
          const t_snk = this.cy.getElementById(cand.sinkId);
          if (!t_src || t_src.length === 0 || !t_snk || t_snk.length === 0) {
            return { success: false, message: "Marked Graph boundary transitions not found on canvas." };
          }

          const self = this;
          return this._executeSESEReduction(cand, function(candidate, opaqueId) {
            const parentCandidateIds = [];
            candidate.nodes.forEach(function(nid) {
              const n = self.cy.getElementById(nid);
              if (n && n.length > 0) {
                const p = n.data('parent') || null;
                if (p && !parentCandidateIds.includes(p)) parentCandidateIds.push(p);
              }
            });
            const parentId = self._findLowestCommonAncestorMultiple(parentCandidateIds);

            const boundaryInArcs = [];
            t_src.incomers('edge').forEach(function(edge) {
              const srcNode = edge.source();
              if (!candidate.nodes.has(srcNode.id())) {
                boundaryInArcs.push({
                  edgeId: edge.id(),
                  sourceId: srcNode.id(),
                  targetId: opaqueId,
                  originalTargetId: t_src.id(),
                  weight: edge.data('weight') || 1,
                  classes: edge.classes().join(' ')
                });
              }
            });

            const boundaryOutArcs = [];
            t_snk.outgoers('edge').forEach(function(edge) {
              const tgtNode = edge.target();
              if (!candidate.nodes.has(tgtNode.id())) {
                boundaryOutArcs.push({
                  edgeId: edge.id(),
                  sourceId: opaqueId,
                  originalSourceId: t_snk.id(),
                  targetId: tgtNode.id(),
                  weight: edge.data('weight') || 1,
                  classes: edge.classes().join(' ')
                });
              }
            });

            const rawSrc = t_src.data('raw_label') || t_src.data('label') || t_src.id();
            const rawSnk = t_snk.data('raw_label') || t_snk.data('label') || t_snk.id();
            const rawLabel = `MarkedGraph(${rawSrc}..${rawSnk})`;
            const srcNode = self.cy.getElementById(candidate.sourceId);
            const entryPos = srcNode && srcNode.length > 0 ? Object.assign({}, srcNode.position()) : null;

            return {
              consumedNodeIds: candidate.nodes,
              parentCandidateIds: parentCandidateIds,
              parentId: parentId,
              boundaryInArcs: boundaryInArcs,
              boundaryOutArcs: boundaryOutArcs,
              rawSrc: rawSrc,
              rawSnk: rawSnk,
              rawLabel: rawLabel,
              entryPos: entryPos,
              isInternalEdge: function(e) {
                return candidate.nodes.has(e.source().id()) && candidate.nodes.has(e.target().id());
              },
              addBoundaryArcs: function(newId, cy) {
                boundaryInArcs.forEach(function(bArc, idx) {
                  cy.add({
                    group: 'edges',
                    data: {
                      id: `arc_mg_in_${newId}_${idx}`,
                      source: bArc.sourceId,
                      target: newId,
                      weight: bArc.weight
                    },
                    classes: bArc.classes || 'arc'
                  });
                });
                boundaryOutArcs.forEach(function(bArc, idx) {
                  cy.add({
                    group: 'edges',
                    data: {
                      id: `arc_mg_out_${newId}_${idx}`,
                      source: newId,
                      target: bArc.targetId,
                      weight: bArc.weight
                    },
                    classes: bArc.classes || 'arc'
                  });
                });
              }
            };
          });
        }

        _executePlaceSESEReduction(candidate) {
          if (candidate && candidate.componentType === 'Unstructured') {
            const issue = this._getUnstructuredCandidateIssue(candidate, candidate.isGlobalFallback === true, Boolean(candidate.exceptionOutcomes));
            if (issue) return { success: false, message: issue };
            const nodes = candidate.nodes instanceof Set ? candidate.nodes : new Set(candidate.nodes);
            const compTrans = Array.from(nodes).map((id) => this.cy.getElementById(id))
              .filter((node) => node && node.length > 0 && node.hasClass('transition'));
            const current = this._calculateUnstructuredOmega(nodes, compTrans);
            candidate = Object.assign({}, candidate, {
              nodes: nodes,
              compTrans: compTrans,
              diffP: current.diffP,
              diffT: current.diffT,
              arcCount: current.arcCount,
              nodeCount: current.nodeCount,
              weight: current.weight,
              tauSum: current.tauSum,
              tauNew: current.tauNew,
              omega: current.omega
            });
          }
          const p_src = this.cy.getElementById(candidate.sourceId);
          const p_snk = this.cy.getElementById(candidate.sinkId);
          if (!p_src || p_src.length === 0 || !p_snk || p_snk.length === 0) {
            return { success: false, message: `${candidate.componentType} boundary places not found on canvas.` };
          }

          const prefixMap = {
            StateMachine: 'sm',
            WellStructured: 'ws',
            Unstructured: 'un'
          };
          const prefix = prefixMap[candidate.componentType] || candidate.componentType.toLowerCase();

          const self = this;
          return this._executeSESEReduction(candidate, function(cand, opaqueId) {
            const internalNodeIds = new Set();
            cand.nodes.forEach(function(nid) {
              if (nid !== cand.sourceId && nid !== cand.sinkId) {
                internalNodeIds.add(nid);
              }
            });

            const parentCandidateIds = [];
            internalNodeIds.forEach(function(nid) {
              const n = self.cy.getElementById(nid);
              if (n && n.length > 0) {
                const p = n.data('parent') || null;
                if (p && !parentCandidateIds.includes(p)) parentCandidateIds.push(p);
              }
            });

            const srcParent = p_src.data('parent') || null;
            const snkParent = p_snk.data('parent') || null;
            let parentId = self._findLowestCommonAncestorMultiple([srcParent, snkParent, ...parentCandidateIds]);
            if (!parentId && srcParent && snkParent) {
              parentId = self._findLowestCommonAncestor(srcParent, snkParent);
            }
            if (cand.scopeId) parentId = cand.scopeId;

            const boundaryInArcs = [{
              sourceId: cand.sourceId,
              targetId: opaqueId,
              weight: 1,
              classes: 'arc'
            }];
            const boundaryOutArcs = [{
              sourceId: opaqueId,
              targetId: cand.sinkId,
              weight: 1,
              classes: 'arc'
            }];

            const rawSrc = p_src.data('raw_label') || p_src.data('label') || p_src.id();
            const rawSnk = p_snk.data('raw_label') || p_snk.data('label') || p_snk.id();
            const rawLabel = `${cand.componentType}(${rawSrc}..${rawSnk})`;
            const firstInternalId = Array.from(internalNodeIds)[0];
            const firstInternalNode = firstInternalId ? self.cy.getElementById(firstInternalId) : null;
            const entryPos = firstInternalNode && firstInternalNode.length > 0 ? Object.assign({}, firstInternalNode.position()) : null;

            return {
              consumedNodeIds: internalNodeIds,
              parentCandidateIds: parentCandidateIds,
              parentId: parentId,
              boundaryInArcs: boundaryInArcs,
              boundaryOutArcs: boundaryOutArcs,
              rawSrc: rawSrc,
              rawSnk: rawSnk,
              rawLabel: rawLabel,
              entryPos: entryPos,
              isInternalEdge: function(e) {
                return true;
              },
              addBoundaryArcs: function(newId, cy) {
                cy.add({
                  group: 'edges',
                  data: {
                    id: `arc_${prefix}_in_${newId}`,
                    source: cand.sourceId,
                    target: newId,
                    weight: 1
                  },
                  classes: 'arc'
                });
                cy.add({
                  group: 'edges',
                  data: {
                    id: `arc_${prefix}_out_${newId}`,
                    source: newId,
                    target: cand.sinkId,
                    weight: 1
                  },
                  classes: 'arc'
                });
              }
            };
          });
        }

        executeStateMachineContraction(nodeOrSrc, snk = null, scopeId = null) {
          const candidates = scopeId
            ? (this.getActiveStructuralCandidates(scopeId).state_machine || [])
            : this.detectStateMachines();
          const cand = this._findCandidateForNode(candidates, nodeOrSrc, snk);
          if (!cand) {
            return { success: false, message: "No eligible State Machine candidate found for the specified node." };
          }
          return this._executePlaceSESEReduction(cand);
        }

        executeWellStructuredContraction(nodeOrSrc, snk = null, scopeId = null) {
          const candidates = scopeId
            ? (this.getActiveStructuralCandidates(scopeId).well_structured || [])
            : this.detectWellStructured();
          const cand = this._findCandidateForNode(candidates, nodeOrSrc, snk);
          if (!cand) {
            return { success: false, message: "No eligible Well-Structured candidate found for the specified node." };
          }
          return this._executePlaceSESEReduction(cand);
        }

        executeUnstructuredContraction(nodeOrSrc, snk = null, scopeId = null) {
          const candidates = scopeId
            ? (this.getActiveStructuralCandidates(scopeId).unstructured || [])
            : this.detectUnstructured();
          const cand = this._findCandidateForNode(candidates, nodeOrSrc, snk);
          if (!cand) {
            return { success: false, message: "No eligible Unstructured candidate found for the specified node." };
          }
          return this._executePlaceSESEReduction(cand);
        }

        static get FOLD_TYPE_REGISTRY() {
          return {
            sequence: {
              targetGroup: 'place',
              className: 'contractible-sequence',
              execute: function(engine, node) { return engine.executeSinglePlaceContraction(node); }
            },
            exception_sequence: {
              targetGroup: 'place',
              className: 'contractible-sequence',
              execute: function(engine, node) { return engine.executeSequenceWithException(node); }
            },
            exception_choice: {
              targetGroup: 'place', className: 'contractible-choice',
              execute: function(engine, node) { return engine.executeChoiceWithException(node); }
            },
            choice: {
              targetGroup: 'place',
              className: 'contractible-choice',
              execute: function(engine, node) { return engine.executeChoiceContraction(node); }
            },
            exception_while: {
              targetGroup: 'place', className: 'contractible-while',
              execute: function(engine, node) { return engine.executeWhileWithException(node); }
            },
            while: {
              targetGroup: 'place',
              className: 'contractible-while',
              execute: function(engine, node) { return engine.executeWhileContraction(node); }
            },
            state_machine: {
              targetGroup: 'place',
              className: 'contractible-state-machine',
              execute: function(engine, node, scopeId) { return engine.executeStateMachineContraction(node, null, scopeId); }
            },
            exception_state_machine: {
              targetGroup: 'place', className: 'contractible-state-machine',
              execute: function(engine, node, scopeId) { return engine.executeStructuralWithException(node, null, scopeId, 'StateMachine'); }
            },
            exception_marked_graph: {
              targetGroup: 'transition', className: 'contractible-marked-graph',
              execute: function(engine, node, scopeId) { return engine.executeStructuralWithException(node, null, scopeId, 'MarkedGraph'); }
            },
            exception_well_structured: {
              targetGroup: 'place', className: 'contractible-well-structured',
              execute: function(engine, node, scopeId) { return engine.executeStructuralWithException(node, null, scopeId, 'WellStructured'); }
            },
            exception_unstructured: {
              targetGroup: 'place', className: 'contractible-unstructured',
              execute: function(engine, node, scopeId) { return engine.executeStructuralWithException(node, null, scopeId, 'Unstructured'); }
            },
            marked_graph: {
              targetGroup: 'transition',
              className: 'contractible-marked-graph',
              execute: function(engine, node, scopeId) { return engine.executeMarkedGraphContraction(node, null, scopeId); }
            },
            well_structured: {
              targetGroup: 'place',
              className: 'contractible-well-structured',
              execute: function(engine, node, scopeId) { return engine.executeWellStructuredContraction(node, null, scopeId); }
            },
            unstructured: {
              targetGroup: 'place',
              className: 'contractible-unstructured',
              execute: function(engine, node, scopeId) { return engine.executeUnstructuredContraction(node, null, scopeId); }
            }
          };
        }

        static get ALL_PLACE_CONTRACTIBLE_CLASSES() {
          return Object.values(LiveFoldReductionEngine.FOLD_TYPE_REGISTRY)
            .filter(function(def) { return def.targetGroup === 'place'; })
            .map(function(def) { return def.className; });
        }

        static getMatchingFoldType(node) {
          if (!node || typeof node.hasClass !== 'function') return null;
          const registry = LiveFoldReductionEngine.FOLD_TYPE_REGISTRY;
          for (const [key, meta] of Object.entries(registry)) {
            if (node.hasClass(meta.className)) {
              return key;
            }
          }
          return null;
        }
      }

      const FOLD_TYPE_REGISTRY = LiveFoldReductionEngine.FOLD_TYPE_REGISTRY;
      const ALL_PLACE_CONTRACTIBLE_CLASSES = LiveFoldReductionEngine.ALL_PLACE_CONTRACTIBLE_CLASSES;


  return {
    SESEInfrastructure,
    LiveFoldReductionEngine,
    FOLD_TYPE_REGISTRY,
    ALL_PLACE_CONTRACTIBLE_CLASSES
  };
});
